from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SANDBOX_ROOT = (PROJECT_ROOT / "workspace" / "sandbox").resolve()

MAX_FILE_SIZE = 1_000_000


class FilesystemTool:
    """Робота з файлами всередині Bohrium sandbox та поза ним (з дозволом)."""

    def resolve_target(self, path=""):
        """Повертає (resolved_path, is_inside_sandbox)."""

        if path is None:
            path = ""

        if not isinstance(path, str):
            raise ValueError("Шлях має бути рядком.")

        value = path.strip()

        if not value:
            target = SANDBOX_ROOT
        else:
            raw = Path(value).expanduser()

            if raw.is_absolute():
                target = raw.resolve(strict=False)
            else:
                parts = raw.parts

                # Підтримуємо обидва варіанти:
                # projects/file.py
                # workspace/sandbox/projects/file.py
                if parts[:2] == ("workspace", "sandbox"):
                    raw = Path(*parts[2:])

                target = (SANDBOX_ROOT / raw).resolve(strict=False)

        try:
            target.relative_to(SANDBOX_ROOT)
            inside = True
        except ValueError:
            inside = False

        return target, inside

    def _resolve(self, path="", allow_outside=False):
        target, inside = self.resolve_target(path)

        if not inside and not allow_outside:
            raise PermissionError(
                "Доступ за межі workspace заборонений без дозволу користувача."
            )

        return target

    @staticmethod
    def _display_path(target):
        try:
            return str(target.relative_to(PROJECT_ROOT))
        except ValueError:
            return str(target)

    def list_dir(self, path="", allow_outside=False):
        """Показує вміст папки."""

        target = self._resolve(path, allow_outside)

        if not target.exists():
            raise FileNotFoundError(f"Папку не знайдено: {path}")

        if not target.is_dir():
            raise NotADirectoryError(f"Це не папка: {path}")

        items = []

        for item in sorted(target.iterdir(), key=lambda p: p.name.lower()):
            kind = "папка" if item.is_dir() else "файл"
            items.append({
                "name": item.name,
                "type": kind,
            })

        return items

    def read_file(self, path, allow_outside=False):
        """Читає текстовий файл."""

        target = self._resolve(path, allow_outside)

        if not target.is_file():
            raise FileNotFoundError(f"Файл не знайдено: {path}")

        if target.stat().st_size > MAX_FILE_SIZE:
            raise ValueError("Файл перевищує ліміт 1 МБ.")

        return target.read_text(encoding="utf-8")

    def create_file(self, path, content="", allow_outside=False):
        """Створює новий файл, не перезаписуючи існуючий."""

        target = self._resolve(path, allow_outside)

        if len(content.encode("utf-8")) > MAX_FILE_SIZE:
            raise ValueError("Вміст перевищує ліміт 1 МБ.")

        if not target.parent.exists():
            target.parent.mkdir(parents=True, exist_ok=True)

        # Повторна перевірка після створення батьківських папок.
        target = self._resolve(path, allow_outside)

        with target.open("x", encoding="utf-8") as file:
            file.write(content)

        return {
            "success": True,
            "action": "create_file",
            "path": self._display_path(target),
        }

    def write_file(self, path, content, allow_outside=False):
        """Перезаписує вміст існуючого файлу."""

        target = self._resolve(path, allow_outside)

        if not target.is_file():
            raise FileNotFoundError(f"Файл не знайдено: {path}")

        if len(content.encode("utf-8")) > MAX_FILE_SIZE:
            raise ValueError("Вміст перевищує ліміт 1 МБ.")

        target.write_text(content, encoding="utf-8")

        return {
            "success": True,
            "action": "write_file",
            "path": self._display_path(target),
        }

    def create_dir(self, path, allow_outside=False):
        """Створює папку."""

        target = self._resolve(path, allow_outside)

        target.mkdir(parents=True, exist_ok=False)

        return {
            "success": True,
            "action": "create_dir",
            "path": self._display_path(target),
        }
