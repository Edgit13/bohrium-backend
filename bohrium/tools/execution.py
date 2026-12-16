
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

try:
    import resource
except ImportError:
    resource = None


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SANDBOX_ROOT = (PROJECT_ROOT / "workspace" / "sandbox").resolve()

BWRAP = shutil.which("bwrap")
PYTHON = "/usr/bin/python3.14"

TIMEOUT = 10
MAX_FILE_SIZE = 1_000_000
MAX_OUTPUT_SIZE = 5 * 1024 * 1024
MAX_MEMORY = 512 * 1024 * 1024


class PythonExecutionTool:
    """Запуск Python-файлів у bubblewrap sandbox."""

    def __init__(self):
        if not BWRAP:
            raise RuntimeError("bubblewrap не встановлений.")

        if not Path(PYTHON).is_file():
            raise RuntimeError(
                f"Python не знайдено: {PYTHON}"
            )

        if not SANDBOX_ROOT.is_dir():
            raise RuntimeError(
                "Sandbox Bohrium не знайдено."
            )

    def _resolve(self, path):
        if not isinstance(path, str) or not path.strip():
            raise ValueError("Не вказано шлях до Python-файлу.")

        raw = Path(path)

        if raw.is_absolute():
            raise PermissionError(
                "Абсолютні шляхи заборонені."
            )

        if ".." in raw.parts:
            raise PermissionError(
                "Вихід за межі sandbox заборонений."
            )

        if raw.parts[:2] == ("workspace", "sandbox"):
            raw = Path(*raw.parts[2:])

        target = (SANDBOX_ROOT / raw).resolve()

        try:
            target.relative_to(SANDBOX_ROOT)
        except ValueError:
            raise PermissionError(
                "Доступ за межі sandbox заборонений."
            )

        if not target.is_file():
            raise FileNotFoundError(
                f"Python-файл не знайдено: {path}"
            )

        if target.suffix != ".py":
            raise ValueError(
                "Дозволено запускати тільки .py файли."
            )

        if target.stat().st_size > MAX_FILE_SIZE:
            raise ValueError(
                "Python-файл перевищує ліміт 1 МБ."
            )

        return target

    @staticmethod
    def _set_limits():
        if resource is None:
            return

        resource.setrlimit(
            resource.RLIMIT_CPU,
            (TIMEOUT, TIMEOUT + 1)
        )

        resource.setrlimit(
            resource.RLIMIT_FSIZE,
            (MAX_OUTPUT_SIZE, MAX_OUTPUT_SIZE)
        )

        resource.setrlimit(
            resource.RLIMIT_NOFILE,
            (64, 64)
        )

        resource.setrlimit(
            resource.RLIMIT_CORE,
            (0, 0)
        )

        resource.setrlimit(
            resource.RLIMIT_AS,
            (MAX_MEMORY, MAX_MEMORY)
        )

    def execute_python(self, path):
        target = self._resolve(path)

        relative = target.relative_to(SANDBOX_ROOT)
        workdir = relative.parent

        command = [
            BWRAP,
            "--die-with-parent",
            "--new-session",
            "--unshare-user",
            "--unshare-pid",
            "--unshare-net",
            "--ro-bind", "/usr", "/usr",
            "--ro-bind", "/etc", "/etc",
            "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib", "/lib64",
            "--proc", "/proc",
            "--dev", "/dev",
            "--tmpfs", "/tmp",
            "--bind", str(SANDBOX_ROOT), "/workspace",
            "--chdir", str(Path("/workspace") / workdir),
            "--",
            PYTHON,
            "-s",
            "-E",
            str(Path("/workspace") / relative),
        ]

        stdout_file = tempfile.TemporaryFile()
        stderr_file = tempfile.TemporaryFile()

        process = None

        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=stdout_file,
                stderr=stderr_file,
                start_new_session=True,
                preexec_fn=self._set_limits if resource else None,
                close_fds=True,
            )

            try:
                return_code = process.wait(timeout=TIMEOUT)

            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

                process.wait()

                return {
                    "success": False,
                    "status": "timeout",
                    "return_code": None,
                    "stdout": self._read_output(stdout_file),
                    "stderr": self._read_output(stderr_file),
                    "error": (
                        f"Час виконання перевищив "
                        f"{TIMEOUT} секунд."
                    ),
                }

            stdout = self._read_output(stdout_file)
            stderr = self._read_output(stderr_file)

            return {
                "success": return_code == 0,
                "status": (
                    "completed"
                    if return_code == 0
                    else "error"
                ),
                "return_code": return_code,
                "stdout": stdout,
                "stderr": stderr,
                "error": None if return_code == 0 else (
                    "Програма завершилася з помилкою."
                ),
            }

        finally:
            if process is not None and process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

                process.wait()

            stdout_file.close()
            stderr_file.close()

    @staticmethod
    def _read_output(file):
        file.seek(0)
        data = file.read(MAX_OUTPUT_SIZE)

        return data.decode(
            "utf-8",
            errors="replace"
        )

