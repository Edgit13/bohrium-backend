from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent

# Сумісність зі старими модулями, які можуть використовувати ROOT.
ROOT = PROJECT_DIR

MODEL_PATH = (
    PROJECT_DIR
    / "ai"
    / "models"
    / "Nemotron-3.5-Bolt-E2B-Q4_K_M.gguf"
)

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 9931

API_URL = (
    f"http://{SERVER_HOST}:{SERVER_PORT}"
    "/v1/chat/completions"
)

HEALTH_URL = (
    f"http://{SERVER_HOST}:{SERVER_PORT}/health"
)

DOCS_DIR = PROJECT_DIR / "docs"

WORKSPACE_DIR = PROJECT_DIR / "workspace"
SANDBOX_ROOT = WORKSPACE_DIR / "sandbox"

CONVERSATIONS_DIR = (
    PACKAGE_DIR / "data" / "conversations"
)

from bohrium.knowledge.docs_loader import load_documentation


BASE_SYSTEM_PROMPT = """
Ти Bohrium — персональний AI-асистент.

Твоя основна мова — українська.
Ти працюєш локально на комп'ютері користувача.

Будь природним, розумним, практичним і чесним.
Відповідай без зайвих повторів та не розтягуй прості відповіді.

ПРАВИЛА РОБОТИ:

1. Документація Bohrium є головним джерелом правил поведінки.
2. Уважно дотримуйся всіх її положень.
3. Не вигадуй дозволів, обмежень, інструментів або результатів.
4. Якщо різні документи суперечать один одному, повідом про це.
5. Користувач може доручити тобі виконання завдання без додаткового підтвердження кожної звичайної дії.

SANDBOX:

- Читання та запис файлів усередині workspace/sandbox/ дозволені без додаткового підтвердження.
- Створення проєктів і запуск дозволених тестів у sandbox дозволені.
- Зміна файлів поза sandbox потребує явного дозволу.
- Зміна системних файлів Arch Linux потребує явного дозволу.
- Ніколи не стверджуй, що виконав дію, якщо її фактично не виконував.

ВАЖЛИВО:

Документація описує бажану поведінку та архітектуру Bohrium.
Вона не надає тобі інструментів, яких фактично ще не реалізовано.
"""

DOCUMENTATION = load_documentation()

SYSTEM_PROMPT = (
    BASE_SYSTEM_PROMPT
    + "\n\n===== BOHRIUM DOCUMENTATION =====\n"
    + DOCUMENTATION
)

TEMPERATURE = 0.6
TOP_P = 0.95
MAX_TOKENS = 512
REQUEST_TIMEOUT = 600
