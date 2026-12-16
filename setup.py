
from pathlib import Path

FILES = {
    "bohrium/__init__.py": "",
    "bohrium/core/__init__.py": "",
    "bohrium/memory/__init__.py": "",

    "bohrium/config.py": '''
from pathlib import Path

ROOT = Path(__file__).resolve().parent

MODEL_PATH = ROOT.parent / "gguf-4b-instruct" / "Qwen_Qwen3-4B-Instruct-2507-Q4_K_M.gguf"

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 9931

API_URL = f"http://{SERVER_HOST}:{SERVER_PORT}/v1/chat/completions"
HEALTH_URL = f"http://{SERVER_HOST}:{SERVER_PORT}/health"

SYSTEM_PROMPT = """Ти Bohrium — персональний AI-асистент.
Відповідай грамотною українською мовою.
Якщо користувач пише англійською — відповідай англійською.
Допомагай із програмуванням, Linux та повсякденними завданнями.
Дотримуйся інструкцій, не вигадуй фактів.
Якщо не знаєш відповіді — чесно скажи про це.
Будь природним, точним і корисним.
"""

TEMPERATURE = 0.6
TOP_P = 0.95
MAX_TOKENS = 512
REQUEST_TIMEOUT = 600

CONVERSATIONS_DIR = ROOT / "data" / "conversations"
''',

    "bohrium/memory/history.py": '''
import json
from datetime import datetime

from bohrium.config import CONVERSATIONS_DIR, SYSTEM_PROMPT


class ConversationHistory:
    def __init__(self):
        CONVERSATIONS_DIR.mkdir(parents=True, exist_ok=True)
        self.path = CONVERSATIONS_DIR / "current.json"
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.load()

    def load(self):
        if not self.path.exists():
            return

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            messages = data.get("messages", [])

            if (
                isinstance(messages, list)
                and messages
                and isinstance(messages[0], dict)
                and messages[0].get("role") == "system"
            ):
                self.messages = messages
                self.messages[0]["content"] = SYSTEM_PROMPT
                print("[Memory] Попередній діалог відновлено.")

        except (OSError, json.JSONDecodeError, AttributeError):
            print("[Memory] Не вдалося прочитати історію.")

    def save(self):
        data = {
            "updated_at": datetime.now().astimezone().isoformat(),
            "messages": self.messages,
        }
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)

    def add(self, role, content):
        self.messages.append({"role": role, "content": content})
        self.save()

    def reset(self):
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.save()

    def get_messages(self):
        return self.messages
''',

    "bohrium/core/llm.py": '''
import json
import urllib.error
import urllib.request

from bohrium.config import (
    API_URL, HEALTH_URL, TEMPERATURE, TOP_P,
    MAX_TOKENS, REQUEST_TIMEOUT,
)


class LLMClient:
    def is_available(self):
        try:
            request = urllib.request.Request(HEALTH_URL)
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status == 200
        except (OSError, urllib.error.URLError):
            return False

    def generate(self, messages):
        payload = {
            "messages": messages,
            "temperature": TEMPERATURE,
            "top_p": TOP_P,
            "max_tokens": MAX_TOKENS,
            "stream": False,
        }

        request = urllib.request.Request(
            API_URL,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request, timeout=REQUEST_TIMEOUT
            ) as response:
                result = json.loads(response.read().decode("utf-8"))

            return result["choices"][0]["message"]["content"].strip()

        except urllib.error.HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"LLM API error ({error.code}): {details}"
            ) from error

        except urllib.error.URLError as error:
            raise RuntimeError(
                f"Не вдалося підключитися до llama-server: {error}"
            ) from error

        except (KeyError, IndexError, json.JSONDecodeError) as error:
            raise RuntimeError(
                f"Некоректна відповідь моделі: {error}"
            ) from error
''',

    "bohrium/core/assistant.py": '''
from bohrium.core.llm import LLMClient
from bohrium.memory.history import ConversationHistory


class Assistant:
    def __init__(self):
        self.llm = LLMClient()
        self.history = ConversationHistory()

    def start(self):
        if not self.llm.is_available():
            raise RuntimeError(
                "llama-server недоступний. Спочатку запусти сервер."
            )
        print("[Bohrium] Підключення до Qwen успішне.")

    def chat(self, text):
        text = text.strip()
        if not text:
            return ""

        self.history.add("user", text)

        try:
            answer = self.llm.generate(self.history.get_messages())
        except Exception:
            self.history.messages.pop()
            self.history.save()
            raise

        if not answer:
            self.history.messages.pop()
            self.history.save()
            raise RuntimeError("Модель повернула порожню відповідь.")

        self.history.add("assistant", answer)
        return answer

    def new_conversation(self):
        self.history.reset()
''',

    "bohrium/main.py": '''
from bohrium.core.assistant import Assistant


def main():
    print("================================")
    print("       BOHRIUM AI ASSISTANT")
    print("================================")

    assistant = Assistant()

    try:
        assistant.start()
    except RuntimeError as error:
        print(f"\\n[Error] {error}")
        return

    print("\\nBohrium готовий до роботи.")
    print("Команди: /exit, /new, /history\\n")

    while True:
        try:
            text = input("You > ").strip()

            if not text:
                continue

            if text == "/exit":
                print("Bohrium завершив роботу.")
                break

            if text == "/new":
                assistant.new_conversation()
                print("[Memory] Новий діалог.")
                continue

            if text == "/history":
                count = len(assistant.history.get_messages()) - 1
                print(f"[Memory] Повідомлень: {count}")
                continue

            answer = assistant.chat(text)
            print(f"\\nBohrium > {answer}\\n")

        except (KeyboardInterrupt, EOFError):
            print("\\nBohrium завершив роботу.")
            break

        except Exception as error:
            print(f"\\n[Error] {error}\\n")


if __name__ == "__main__":
    main()
''',
}


def main():
    for name, content in FILES.items():
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content.lstrip(), encoding="utf-8")
        print(f"[OK] {path}")

    Path("bohrium/data/conversations").mkdir(parents=True, exist_ok=True)
    print("\\nBohrium Core created successfully.")


if __name__ == "__main__":
    main()
