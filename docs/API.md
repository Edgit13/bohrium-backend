# Bohrium Local API

API потрібен для інтеграції з Quickshell/Edots. Він використовує лише стандартну бібліотеку Python.

## Запуск

Спочатку запусти `llama-server`, потім у корені проєкту:

```fish
./venv/bin/python -m bohrium.api
```

Адреса: `http://127.0.0.1:9932`. Сервер прив'язаний тільки до loopback — не виставляй його в локальну мережу без автентифікації.

## Endpoints

- `GET /api/v1/health` — перевірка API.
- `GET /api/v1/status` — активна сесія та налаштування.
- `GET /api/v1/sessions` — список сесій.
- `GET /api/v1/sessions/current` — повідомлення активної сесії.
- `POST /api/v1/sessions` JSON `{"title":"Назва"}` — створити сесію.
- `POST /api/v1/sessions/{id}/activate` — активувати сесію.
- `POST /api/v1/settings/shared-history` JSON `{"enabled":true}` — спільний контекст.
- `POST /api/v1/chat` JSON `{"message":"Привіт"}` — запускає запит у фоні, повертає `request_id`.
- `GET /api/v1/chat/{request_id}` — статус/результат.
- `GET /api/v1/permissions/pending` — активні запити на дозвіл.
- `POST /api/v1/permissions/{id}` JSON `{"approved":true}` — дозволити/відхилити дію поза workspace.
- `GET /api/v1/events` — Server-Sent Events (SSE).

## Приклад

```fish
curl http://127.0.0.1:9932/api/v1/status
curl -X POST http://127.0.0.1:9932/api/v1/chat -H 'Content-Type: application/json' -d '{"message":"Привіт"}'
curl -N http://127.0.0.1:9932/api/v1/events
curl http://127.0.0.1:9932/api/v1/permissions/pending
curl -X POST http://127.0.0.1:9932/api/v1/permissions/<id> -H 'Content-Type: application/json' -d '{"approved":true}'
```

## Події

`generation_started`, `generation_status`, `tool_started`, `tool_completed`, `tool_error`, `permission_request`, `permission_resolved`, `token`, `generation_completed`, `generation_error`, `session_changed`, `shared_history_changed`.

Якщо інструмент файлової системи звертається до шляху поза `workspace/sandbox/` (абсолютний шлях, `~/...` або `../`), генерація зупиняється і публікується подія `permission_request` з `permission_id`, `request_id`, `tool`, `action`, `description`, `path` і `timeout_seconds` (180 с). Клієнт має надіслати рішення на `POST /api/v1/permissions/{permission_id}`. Без відповіді дія автоматично відхиляється після тайм-ауту. Після рішення публікується `permission_resolved`.

`tool_started` містить `arguments`, а `tool_completed` — `result` і `sources`. Для `internet.search` та `internet.fetch_url` поле `sources` містить масив `{"title","url"}` із фактично використаними сайтами; клієнт може показувати їх як джерела під відповіддю.

Подія `token` містить тільки текст, який модель віддає як звичайну відповідь. Приватний внутрішній ланцюжок міркувань моделі не розкривається. Замість нього API показує безпечні операційні статуси та фактичні виклики інструментів.

## Quickshell / QML

Мінімальна ідея запиту з QML через `XMLHttpRequest`:

```qml
function sendToBohrium(message) {
    const xhr = new XMLHttpRequest()
    xhr.open("POST", "http://127.0.0.1:9932/api/v1/chat")
    xhr.setRequestHeader("Content-Type", "application/json")
    xhr.onreadystatechange = function() {
        if (xhr.readyState === XMLHttpRequest.DONE)
            console.log("Bohrium:", xhr.status, xhr.responseText)
    }
    xhr.send(JSON.stringify({ message: message }))
}
```

Для live-статусу підключайся до `/api/v1/events` через `EventSource` там, де це підтримує середовище QML, або використовуй Qt Network для SSE.
