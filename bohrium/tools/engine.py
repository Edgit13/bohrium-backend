import json

from bohrium.tools.filesystem import FilesystemTool
from bohrium.tools.execution import PythonExecutionTool
from bohrium.tools.internet import InternetTool


OUTSIDE_PERMISSION_DESCRIPTIONS = {
    "list_dir": "List a directory outside the workspace",
    "read_file": "Read a file outside the workspace",
    "create_file": "Create a file outside the workspace",
    "write_file": "Modify a file outside the workspace",
    "create_dir": "Create a folder outside the workspace",
}


class ToolEngine:

    def __init__(self, permission_manager=None):
        self.filesystem = FilesystemTool()
        self.execution = PythonExecutionTool()
        self.internet = InternetTool()
        self.permission_manager = permission_manager

        self.tools = {
            "filesystem": {
                "list_dir": self.filesystem.list_dir,
                "read_file": self.filesystem.read_file,
                "create_file": self.filesystem.create_file,
                "write_file": self.filesystem.write_file,
                "create_dir": self.filesystem.create_dir,
            },

            "execution": {
                "execute_python": self.execution.execute_python,
            },

            "internet": {
                "search": self.internet.search,
                "fetch_url": self.internet.fetch_url,
            },
        }

    def execute(self, tool_call, request_id=None, session_id=None):

        if not isinstance(tool_call, dict):
            return self._error(
                "Команда повинна бути JSON-об'єктом."
            )

        name = tool_call.get("name")
        arguments = tool_call.get("arguments")

        if not isinstance(name, str):
            return self._error(
                "Некоректна назва інструмента."
            )

        if not isinstance(arguments, dict):
            return self._error(
                "Некоректні аргументи."
            )

        tool = self.tools.get(name)

        if tool is None:
            return self._error(
                f"Невідомий інструмент: {name}"
            )

        action = arguments.get("action")

        if not isinstance(action, str):
            return self._error(
                "Не вказано дію інструмента."
            )

        function = tool.get(action)

        if function is None:
            return self._error(
                f"Невідома дія: {action}",
                name,
                action,
            )

        params = {
            key: value
            for key, value in arguments.items()
            if key != "action"
        }

        try:
            if name == "filesystem":
                params.pop("allow_outside", None)
                path = params.get("path", "")
                target, inside = self.filesystem.resolve_target(path)

                if not inside:
                    approved, reason = self._request_outside_permission(
                        request_id=request_id,
                        session_id=session_id,
                        action=action,
                        requested_path=path,
                        target=target,
                        params=params,
                    )

                    if not approved:
                        if reason == "timeout":
                            error = (
                                "Час очікування дозволу користувача минув. "
                                "Дію поза workspace не виконано."
                            )
                        elif reason == "unavailable":
                            error = (
                                "Дія поза workspace потребує дозволу "
                                "користувача, але механізм дозволів недоступний."
                            )
                        else:
                            error = (
                                "Користувач відхилив виконання дії "
                                "поза workspace."
                            )

                        return {
                            "success": False,
                            "tool": name,
                            "action": action,
                            "permission_denied": True,
                            "error": error,
                            "result": {
                                "success": False,
                                "permission_denied": True,
                                "path": str(target),
                                "reason": reason,
                            },
                        }

                    result = function(**params, allow_outside=True)
                else:
                    result = function(**params)
            else:
                result = function(**params)

            # Не приховуємо помилки внутрішнього інструмента.
            if (
                isinstance(result, dict)
                and result.get("success") is False
            ):
                return {
                    "success": False,
                    "tool": name,
                    "action": action,
                    "result": result,
                    "error": result.get(
                        "error",
                        "Інструмент завершився з помилкою.",
                    ),
                }

            return {
                "success": True,
                "tool": name,
                "action": action,
                "result": result,
            }

        except Exception as error:
            return self._error(
                str(error),
                name,
                action,
            )

    def _request_outside_permission(
        self,
        *,
        request_id,
        session_id,
        action,
        requested_path,
        target,
        params,
    ):
        if self.permission_manager is None:
            return False, "unavailable"

        description = OUTSIDE_PERMISSION_DESCRIPTIONS.get(
            action,
            f"Perform {action} outside the workspace",
        )

        details = {}

        content = params.get("content")

        if isinstance(content, str):
            details["content_bytes"] = len(content.encode("utf-8"))

        return self.permission_manager.request(
            request_id=request_id,
            session_id=session_id,
            tool="filesystem",
            action=action,
            description=description,
            path=str(target),
            requested_path=(
                requested_path
                if isinstance(requested_path, str)
                else None
            ),
            details=details,
        )

    @staticmethod
    def _error(message, name=None, action=None):
        return {
            "success": False,
            "tool": name,
            "action": action,
            "error": message,
        }

    def execute_json(self, raw_json):

        try:
            tool_call = json.loads(raw_json)

        except json.JSONDecodeError as error:
            return self._error(
                f"Некоректний JSON: {error}"
            )

        return self.execute(tool_call)
