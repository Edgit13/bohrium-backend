#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -n "${BOHRIUM_BACKEND:-}" ]]; then
    BACKEND="$BOHRIUM_BACKEND"
elif [[ -d "$SCRIPT_DIR/../bohrium" ]]; then
    BACKEND="$(cd "$SCRIPT_DIR/.." && pwd)"
else
    BACKEND="$HOME/Projects/bohrium-backend"
fi

PYTHON="${BOHRIUM_PYTHON:-$BACKEND/.venv/bin/python}"
MODEL_FILE="${BOHRIUM_MODEL_FILE:-$BACKEND/ai/models/Nemotron-3.5-Bolt-E2B-Q4_K_M.gguf}"
MODEL_NAME="$(basename "$MODEL_FILE")"

OLD_AI="$HOME/.local/share/bohrium-qwen"
OLD_API="$HOME/Downloads/Bohrium-Sessions-API-Observability"

STATE="${BOHRIUM_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/bohrium}"
LOGS="$STATE/logs"
MODEL_PID="$STATE/model.pid"
API_PID="$STATE/api.pid"

MODEL_URL="http://127.0.0.1:9931/health"
API_URL="http://127.0.0.1:9932/api/v1/health"

mkdir -p "$LOGS"

port_ready() {
    curl -fsS --max-time 2 "$1" >/dev/null 2>&1
}

pid_alive() {
    [[ -f "$1" ]] && kill -0 "$(cat "$1")" 2>/dev/null
}

is_model_process() {
    local pid="$1"
    [[ -r "/proc/$pid/cmdline" ]] || return 1
    grep -aFq -- "llama-server" "/proc/$pid/cmdline" &&
    grep -aFq -- "$MODEL_NAME" "/proc/$pid/cmdline"
}

is_api_process() {
    local pid="$1"
    [[ -r "/proc/$pid/cmdline" ]] || return 1
    grep -aFq -- "bohrium.api" "/proc/$pid/cmdline" || return 1

    local cwd
    cwd="$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)"
    [[ "$cwd" == "$BACKEND" || "$cwd" == "$OLD_API" ]]
}

stop_service() {
    local name="$1"
    local pidfile="$2"
    local kind="$3"

    if [[ ! -f "$pidfile" ]]; then
        echo "[INFO] $name: PID file absent."
        return 0
    fi

    local pid
    pid="$(cat "$pidfile")"

    if ! kill -0 "$pid" 2>/dev/null; then
        echo "[INFO] $name: stale PID file."
        rm -f "$pidfile"
        return 0
    fi

    if [[ "$kind" == "model" ]]; then
        if ! is_model_process "$pid"; then
            echo "[ERROR] PID $pid is not the expected model process. Not stopping it."
            return 1
        fi
    else
        if ! is_api_process "$pid"; then
            echo "[ERROR] PID $pid is not the expected Bohrium API process. Not stopping it."
            return 1
        fi
    fi

    echo "[STOP] $name (PID $pid)"
    kill -TERM "$pid"

    for _ in {1..20}; do
        if ! kill -0 "$pid" 2>/dev/null; then
            rm -f "$pidfile"
            echo "[OK] $name stopped."
            return 0
        fi
        sleep 1
    done

    echo "[ERROR] $name did not stop within 20 seconds. Not forcing termination."
    return 1
}

start_model() {
    if [[ ! -x "$(command -v llama-server || true)" ]]; then
        echo "[ERROR] llama-server not found."
        return 1
    fi

    if [[ ! -f "$MODEL_FILE" ]]; then
        echo "[ERROR] Model file not found: $MODEL_FILE"
        return 1
    fi

    if port_ready "$MODEL_URL"; then
        if pid_alive "$MODEL_PID" && is_model_process "$(cat "$MODEL_PID")"; then
            echo "[OK] Managed model already running."
            return 0
        fi
        echo "[ERROR] Port 9931 is occupied by a process not managed as the new model."
        echo "Use status and inspect the process before proceeding."
        return 1
    fi

    echo "[START] Model from backend..."
    nohup llama-server \
        -m "$MODEL_FILE" \
        --host 127.0.0.1 \
        --port 9931 \
        --no-webui \
        --jinja \
        --reasoning off \
        > "$LOGS/model.log" 2>&1 &

    local pid=$!
    echo "$pid" > "$MODEL_PID"

    for _ in {1..90}; do
        if port_ready "$MODEL_URL"; then
            echo "[OK] Model ready. PID $pid"
            return 0
        fi
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "[ERROR] Model process exited. See $LOGS/model.log"
            return 1
        fi
        sleep 2
    done

    echo "[ERROR] Model did not become ready. See $LOGS/model.log"
    return 1
}

start_api() {
    if [[ ! -x "$PYTHON" ]]; then
        echo "[ERROR] Backend Python not found: $PYTHON"
        return 1
    fi

    if port_ready "$API_URL"; then
        if pid_alive "$API_PID" && is_api_process "$(cat "$API_PID")"; then
            echo "[OK] Managed API already running."
            return 0
        fi
        echo "[ERROR] Port 9932 is occupied by a process not managed as the new API."
        return 1
    fi

    echo "[START] Bohrium API from backend..."
    cd "$BACKEND"

    nohup "$PYTHON" -m bohrium.api \
        > "$LOGS/api.log" 2>&1 &

    local pid=$!
    echo "$pid" > "$API_PID"

    for _ in {1..30}; do
        if port_ready "$API_URL"; then
            echo "[OK] Bohrium API ready. PID $pid"
            return 0
        fi
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "[ERROR] API process exited. See $LOGS/api.log"
            return 1
        fi
        sleep 1
    done

    echo "[ERROR] API did not become ready. See $LOGS/api.log"
    return 1
}

status() {
    echo "========== BOHRIUM STATUS =========="

    if port_ready "$MODEL_URL"; then
        if pid_alive "$MODEL_PID" && is_model_process "$(cat "$MODEL_PID")"; then
            echo "Model:       RUNNING (managed)"
        else
            echo "Model:       RESPONDING (not verified as managed)"
        fi
    else
        echo "Model:       OFFLINE"
    fi

    if port_ready "$API_URL"; then
        if pid_alive "$API_PID" && is_api_process "$(cat "$API_PID")"; then
            echo "API:         RUNNING (managed)"
            echo "Python:      $PYTHON"
        else
            echo "API:         RESPONDING (not verified as managed)"
        fi
    else
        echo "API:         OFFLINE"
    fi

    echo "Backend:     $BACKEND"
    echo "Model file:  $MODEL_FILE"
    echo "Logs:        $LOGS"
    echo "===================================="
}

start_all() {
    start_model
    start_api
    status
}

stop_all() {
    stop_service "Bohrium API" "$API_PID" "api"
    stop_service "Model" "$MODEL_PID" "model"
    status
}

case "${1:-start}" in
    start)
        start_all
        ;;
    stop)
        stop_all
        ;;
    restart)
        stop_all
        start_all
        ;;
    status)
        status
        ;;
    logs)
        tail -n 60 -f "$LOGS/model.log" "$LOGS/api.log"
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|status|logs}"
        exit 1
        ;;
esac
