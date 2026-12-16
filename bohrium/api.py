
import re
import json
import queue
import threading
import uuid

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from bohrium.core.assistant import Assistant
from bohrium.core.events import EventHub


HOST = "127.0.0.1"
PORT = 9932

hub = EventHub()
assistant = Assistant(event_hub=hub)

requests = {}
requests_lock = threading.RLock()


class Handler(BaseHTTPRequestHandler):
    server_version = "BohriumLocalAPI/1.1"

    def log_message(self, fmt, *args):
        print("[API] " + (fmt % args))

    def _send(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length", "0"))

        if length > 1024 * 1024:
            raise ValueError("Request body завеликий (максимум 1 MiB).")

        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8"))

        if not isinstance(data, dict):
            raise ValueError("Очікувався JSON object.")

        return data

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/v1/health":
            return self._send(200, {
                "ok": True,
                "service": "bohrium",
            })

        if path == "/api/v1/status":
            return self._send(200, {
                "ok": True,
                "session_id": assistant.history.active_id,
                "shared_history": assistant.history.shared_history,
                "sessions": len(assistant.history.sessions),
                "model_available": assistant.llm.is_available(),
                "pending_permissions": assistant.permissions.pending_count(),
            })

        if path == "/api/v1/permissions/pending":
            return self._send(200, {
                "permissions": assistant.permissions.list_pending(),
            })

        if path == "/api/v1/sessions":
            return self._send(200, {
                "sessions": assistant.history.list_sessions(),
            })

        if path == "/api/v1/sessions/current":
            return self._send(200, {
                "session_id": assistant.history.active_id,
                "messages": assistant.history.current_messages(),
            })

        if path.startswith("/api/v1/chat/"):
            request_id = path.rsplit("/", 1)[-1]

            with requests_lock:
                result = requests.get(request_id)

            if result is None:
                return self._send(404, {"error": "not found"})

            return self._send(200, result)

        if path == "/api/v1/events":
            return self._events(parse_qs(parsed.query))

        return self._send(404, {"error": "not found"})

    def _events(self, query):
        last_event_id = self.headers.get("Last-Event-ID")
        after_value = (
            last_event_id
            if last_event_id
            else query.get("after", ["0"])[0]
        )

        try:
            after = int(after_value)
        except ValueError:
            after = 0

        request_id = query.get("request_id", [None])[0]

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        subscriber = hub.subscribe()

        def send_event(event):
            payload = json.dumps(event, ensure_ascii=False)
            self.wfile.write(
                f'id: {event["id"]}\ndata: {payload}\n\n'.encode("utf-8")
            )
            self.wfile.flush()

        try:
            for event in hub.recent(after):
                if (
                    not request_id
                    or event.get("request_id") == request_id
                    or event["type"] in (
                        "session_changed",
                        "shared_history_changed",
                    )
                ):
                    send_event(event)

            while True:
                try:
                    event = subscriber.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    continue

                if (
                    request_id
                    and event.get("request_id") != request_id
                    and event["type"] not in (
                        "session_changed",
                        "shared_history_changed",
                    )
                ):
                    continue

                send_event(event)

        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            hub.unsubscribe(subscriber)

    def do_POST(self):
        try:
            data = self._body()
            path = urlparse(self.path).path

            if path == "/api/v1/chat":
                message = data.get("message")

                if not isinstance(message, str) or not message.strip():
                    return self._send(
                        400,
                        {"error": "Поле message обов'язкове."},
                    )

                request_id = uuid.uuid4().hex

                with requests_lock:
                    requests[request_id] = {
                        "request_id": request_id,
                        "status": "running",
                        "response": "",
                    }

                def run_chat():
                    try:
                        answer = assistant.chat(
                            message,
                            request_id=request_id,
                        )

                        with requests_lock:
                            requests[request_id] = {
                                "request_id": request_id,
                                "status": "completed",
                                "response": answer,
                            }

                    except Exception as exc:
                        with requests_lock:
                            requests[request_id] = {
                                "request_id": request_id,
                                "status": "error",
                                "error": str(exc),
                            }

                threading.Thread(
                    target=run_chat,
                    daemon=True,
                ).start()

                return self._send(202, {
                    "request_id": request_id,
                    "status": "running",
                })

            if path == "/api/v1/sessions":
                title = data.get("title", "Нова розмова")

                if not isinstance(title, str):
                    return self._send(400, {"error": "Некоректний title."})

                session_id = assistant.new_conversation(title)

                return self._send(201, {
                    "session_id": session_id,
                })

            if path.startswith("/api/v1/sessions/") and path.endswith("/activate"):
                session_id = path.split("/")[-2]

                try:
                    assistant.switch_conversation(session_id)
                except KeyError:
                    return self._send(404, {"error": "Сесію не знайдено."})

                return self._send(200, {
                    "session_id": session_id,
                    "active": True,
                })

            if path.startswith("/api/v1/permissions/"):
                permission_id = path.rsplit("/", 1)[-1]

                if not re.fullmatch(r"[0-9a-f]{32}", permission_id):
                    return self._send(
                        400,
                        {"error": "Некоректний ID запиту на дозвіл."},
                    )

                approved = data.get("approved")

                if not isinstance(approved, bool):
                    return self._send(
                        400,
                        {"error": "Поле approved має бути boolean."},
                    )

                try:
                    resolved = assistant.permissions.resolve(
                        permission_id,
                        approved,
                    )
                except KeyError as exc:
                    return self._send(404, {"error": exc.args[0]})

                return self._send(200, {
                    "ok": True,
                    "permission_id": permission_id,
                    "approved": resolved,
                })

            if path == "/api/v1/settings/shared-history":
                enabled = data.get("enabled")

                if not isinstance(enabled, bool):
                    return self._send(
                        400,
                        {"error": "Поле enabled має бути boolean."},
                    )

                assistant.history.set_shared_history(enabled)

                hub.publish(
                    "shared_history_changed",
                    enabled=enabled,
                )

                return self._send(200, {"enabled": enabled})

            return self._send(404, {"error": "not found"})

        except (ValueError, json.JSONDecodeError) as exc:
            return self._send(400, {"error": str(exc)})

    def do_DELETE(self):
        path = urlparse(self.path).path
        prefix = "/api/v1/sessions/"

        if not path.startswith(prefix):
            return self._send(404, {"error": "not found"})

        session_id = path[len(prefix):]

        if not re.fullmatch(r"[0-9a-f]{32}", session_id):
            return self._send(400, {
                "error": "Некоректний ID сесії."
            })

        # Не дозволяємо видаляти сесії під час генерації.
        with requests_lock:
            running = any(
                item.get("status") == "running"
                for item in requests.values()
            )

            if running:
                return self._send(409, {
                    "error": "Не можна видаляти сесію під час генерації."
                })

            try:
                active_session_id = assistant.history.delete_session(
                    session_id
                )
            except KeyError:
                return self._send(404, {
                    "error": "Сесію не знайдено."
                })
            except ValueError as exc:
                return self._send(400, {
                    "error": str(exc)
                })
            except OSError as exc:
                return self._send(500, {
                    "error": f"Не вдалося видалити сесію: {exc}"
                })

        hub.publish(
            "session_changed",
            session_id=active_session_id,
            deleted_session_id=session_id,
        )

        return self._send(200, {
            "ok": True,
            "deleted_session_id": session_id,
            "active_session_id": active_session_id,
        })

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "null")
        self.send_header(
            "Access-Control-Allow-Methods",
            "GET, POST, DELETE, OPTIONS",
        )
        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type, Last-Event-ID",
        )
        self.end_headers()


def main():
    if not assistant.llm.is_available():
        print(
            "[API] Увага: llama-server недоступний; "
            "API все одно запускається."
        )

    server = ThreadingHTTPServer((HOST, PORT), Handler)

    print(f"[Bohrium API] http://{HOST}:{PORT}")
    print(f"[Bohrium API] Health: http://{HOST}:{PORT}/api/v1/health")
    print(f"[Bohrium API] SSE: http://{HOST}:{PORT}/api/v1/events")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Bohrium API] Зупинка...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
