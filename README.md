# Bohrium Backend

Local backend for **Bohrium**, a private AI assistant that runs on your own
machine. It connects to `llama-server` for generation, exposes a small HTTP API
with Server-Sent Events (SSE), manages chat sessions, runs sandboxed Python,
provides internet search/fetch tools, and asks the user for approval before
filesystem actions outside `workspace/sandbox/`.

## Features

- **Local LLM** via `llama-server` (`127.0.0.1:9931`).
- **HTTP API + SSE** on `127.0.0.1:9932`: streaming tokens, live activity
  events, tool calls, source links and permission prompts.
- **Persistent sessions** with optional shared context between chats.
- **Filesystem tools** inside `workspace/sandbox/`; paths outside the sandbox
  pause generation and require explicit Allow / Deny approval.
- **Sandboxed Python execution** through bubblewrap (`bwrap`) with no network.
- **Internet tools** (`search`, `fetch_url`) with SSRF protections and source
  reporting.
- **Documentation-aware system prompt** loaded from `docs/`.

## Requirements

- Linux with Python 3.14 (the sandbox runner expects `/usr/bin/python3.14`).
- `bubblewrap` (`bwrap`) for Python execution.
- `llama-server` plus a compatible GGUF model at
  `ai/models/Nemotron-3.5-Bolt-E2B-Q4_K_M.gguf` (models are not tracked here).
- No third-party Python packages are required; use a virtual environment for
  isolation.

## Setup

```sh
git clone https://github.com/Edgit13/bohrium-backend
cd bohrium-backend
python3 -m venv .venv
mkdir -p ai/models
# Put Nemotron-3.5-Bolt-E2B-Q4_K_M.gguf in ai/models/
```

Start the model server:

```sh
llama-server \
  -m ai/models/Nemotron-3.5-Bolt-E2B-Q4_K_M.gguf \
  --host 127.0.0.1 --port 9931 --no-webui --jinja --reasoning off
```

Start the API:

```sh
.venv/bin/python -u -m bohrium.api
```

Health/status check:

```sh
curl http://127.0.0.1:9932/api/v1/status
```

Control both services (uses `~/.local/state/bohrium` for logs and PID files):

```sh
./scripts/bohrium-control.sh start
./scripts/bohrium-control.sh status
./scripts/bohrium-control.sh logs
./scripts/bohrium-control.sh stop
```

`BOHRIUM_BACKEND`, `BOHRIUM_PYTHON`, `BOHRIUM_MODEL_FILE` and
`BOHRIUM_STATE_DIR` can override the defaults.

The desktop client lives at
[`Edgit13/bohrium-desktop`](https://github.com/Edgit13/bohrium-desktop); its
`install.sh` can install a `bohrium-control` wrapper for this backend.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests
```

## API overview

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/status` | Health, active session, model availability |
| `GET /api/v1/sessions` | Session list |
| `GET /api/v1/sessions/current` | Active session history |
| `POST /api/v1/sessions` | Create a session |
| `DELETE /api/v1/sessions/{id}` | Delete a session |
| `POST /api/v1/sessions/{id}/activate` | Switch active session |
| `POST /api/v1/chat` | Start a completion |
| `GET /api/v1/events` | SSE stream of tokens, tools, sources and permissions |
| `POST /api/v1/settings/shared-history` | Toggle shared context |
| `GET /api/v1/permissions/pending` | Pending outside-workspace approvals |
| `POST /api/v1/permissions/{id}` | Approve or deny a pending action |

Full details (in Ukrainian) are in [`docs/API.md`](docs/API.md).

## Project layout

```text
bohrium/
  api.py            HTTP + SSE server
  config.py         Paths, model settings and base system prompt
  core/
    assistant.py    Generation loop, tool parsing and source extraction
    events.py       Event hub for SSE
    llm.py          OpenAI-compatible llama-server client
    permissions.py  Pending approval manager with timeouts
  knowledge/
    docs_loader.py  Loads docs/ into the system prompt
  memory/
    history.py      Sessions, persistence and shared history
  tools/
    engine.py       Tool dispatch and outside-workspace permissions
    execution.py    Bubblewrap Python sandbox
    filesystem.py   File operations
    internet.py     Bing RSS search and public page fetch
docs/               Operational docs and API reference
tests/              Unit tests
workspace/sandbox/  Runtime workspace for files and sandboxed projects
```

Runtime conversations, model weights, virtualenvs and sandbox contents are
ignored by git.
