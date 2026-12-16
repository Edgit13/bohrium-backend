import threading
import uuid


class PermissionManager:
    """Requests user approval for sensitive tool actions and waits for a decision."""

    def __init__(self, event_hub=None, timeout=180):
        self.events = event_hub
        self.timeout = timeout
        self._lock = threading.RLock()
        self._pending = {}

    def _publish(self, event_type, **data):
        if self.events:
            self.events.publish(event_type, **data)

    def request(
        self,
        *,
        request_id,
        session_id=None,
        tool,
        action,
        description,
        path=None,
        requested_path=None,
        details=None,
    ):
        permission_id = uuid.uuid4().hex

        pending = {
            "event": threading.Event(),
            "approved": False,
            "reason": "timeout",
            "request_id": request_id,
            "tool": tool,
            "action": action,
        }

        with self._lock:
            self._pending[permission_id] = pending

        self._publish(
            "permission_request",
            permission_id=permission_id,
            request_id=request_id,
            session_id=session_id,
            tool=tool,
            action=action,
            description=description,
            path=path,
            requested_path=requested_path,
            details=details or {},
            timeout_seconds=self.timeout,
        )

        signaled = pending["event"].wait(self.timeout)

        if not signaled:
            with self._lock:
                self._pending.pop(permission_id, None)

            self._publish(
                "permission_resolved",
                permission_id=permission_id,
                request_id=request_id,
                tool=tool,
                action=action,
                approved=False,
                reason="timeout",
            )

            return False, "timeout"

        return bool(pending["approved"]), pending["reason"]

    def resolve(self, permission_id, approved):
        with self._lock:
            pending = self._pending.pop(permission_id, None)

            if pending is None:
                raise KeyError(
                    "Запит на дозвіл не знайдено або вже оброблено."
                )

            pending["approved"] = bool(approved)
            pending["reason"] = "user"
            pending["event"].set()

            request_id = pending["request_id"]
            tool = pending["tool"]
            action = pending["action"]

        self._publish(
            "permission_resolved",
            permission_id=permission_id,
            request_id=request_id,
            tool=tool,
            action=action,
            approved=bool(approved),
            reason="user",
        )

        return bool(approved)

    def list_pending(self):
        with self._lock:
            return [
                {
                    "permission_id": permission_id,
                    "request_id": pending["request_id"],
                    "tool": pending["tool"],
                    "action": pending["action"],
                }
                for permission_id, pending in self._pending.items()
            ]

    def pending_count(self):
        with self._lock:
            return len(self._pending)
