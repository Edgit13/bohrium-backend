from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = ROOT / "docs"

DOCUMENTS = [
    "README.md",
    "PERSONALITY.md",
    "RULES.md",
    "TOOLS.md",
    "PLUGINS.md",
    "SANDBOX.md",
    "INTERNET.md",
    "SESSIONS.md",
    "API.md",
    "OBSERVABILITY.md",
    "EXAMPLES.md",
]

# Усі поточні документи займають приблизно 30 KB.
# Залишаємо запас для подальшого розвитку документації.
MAX_DOCUMENT_SIZE = 50000


def load_documentation():
    """Load all approved Bohrium documentation."""

    sections = []
    total_size = 0
    loaded = 0
    missing = []

    for filename in DOCUMENTS:
        path = DOCS_DIR / filename

        if not path.is_file():
            missing.append(filename)
            print(
                f"[Knowledge] Відсутній документ: {filename}"
            )
            continue

        try:
            content = path.read_text(
                encoding="utf-8"
            ).strip()

        except OSError as error:
            print(
                f"[Knowledge] Помилка читання "
                f"{filename}: {error}"
            )
            continue

        if not content:
            print(
                f"[Knowledge] Порожній документ: {filename}"
            )
            continue

        remaining = MAX_DOCUMENT_SIZE - total_size

        if len(content) > remaining:
            print(
                f"[Knowledge] Документ не завантажено "
                f"через ліміт: {filename}"
            )
            break

        sections.append(
            f"\n\n===== {filename} =====\n{content}"
        )

        total_size += len(content)
        loaded += 1

    print(
        f"[Knowledge] Завантажено документів: "
        f"{loaded}/{len(DOCUMENTS)}"
    )

    print(
        f"[Knowledge] Обсяг документації: "
        f"{total_size}/{MAX_DOCUMENT_SIZE} символів"
    )

    if missing:
        print(
            "[Knowledge] Відсутні: "
            + ", ".join(missing)
        )

    return "\n".join(sections)
