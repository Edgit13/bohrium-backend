
import json
import uuid
from datetime import datetime
from pathlib import Path

from bohrium.config import CONVERSATIONS_DIR, SYSTEM_PROMPT


class ConversationHistory:
    def __init__(self):
        self.root = CONVERSATIONS_DIR
        self.sessions_dir = self.root / "sessions"
        self.state_path = self.root / "state.json"
        self.settings_path = self.root / "settings.json"
        self.legacy_path = self.root / "current.json"

        self.root.mkdir(parents=True, exist_ok=True)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)

        self.sessions = {}
        self.active_id = None
        self.shared_history = False
        self.messages = []

        self._load_settings()
        self._load_sessions()

        if not self.sessions:
            self._migrate_legacy()

        if not self.sessions:
            self.new_session("Нова розмова")

        self._load_active_session()

    @staticmethod
    def _now():
        return datetime.now().astimezone().isoformat()

    def _session_path(self, session_id):
        return self.sessions_dir / f"{session_id}.json"

    def _load_settings(self):
        try:
            data = json.loads(self.settings_path.read_text(encoding="utf-8"))
            self.shared_history = bool(data.get("shared_history", False))
        except (OSError, json.JSONDecodeError, AttributeError):
            self.shared_history = False

    def _save_settings(self):
        self._atomic_write(
            self.settings_path,
            {"shared_history": self.shared_history},
        )

    @staticmethod
    def _atomic_write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(path)

    def _load_sessions(self):
        for path in self.sessions_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                session_id = data.get("id", path.stem)
                messages = data.get("messages", [])

                if not isinstance(messages, list):
                    continue

                if not all(isinstance(item, dict) for item in messages):
                    continue

                self.sessions[session_id] = {
                    "id": session_id,
                    "title": data.get("title", "Розмова"),
                    "created_at": data.get("created_at", self._now()),
                    "updated_at": data.get("updated_at", self._now()),
                    "messages": messages,
                }
            except (OSError, json.JSONDecodeError, AttributeError):
                print(f"[Memory] Не вдалося прочитати сесію: {path.name}")

        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            candidate = state.get("active_id")
            if candidate in self.sessions:
                self.active_id = candidate
        except (OSError, json.JSONDecodeError, AttributeError):
            pass

    def _migrate_legacy(self):
        if not self.legacy_path.exists():
            return

        try:
            data = json.loads(self.legacy_path.read_text(encoding="utf-8"))
            messages = data.get("messages", [])

            if not isinstance(messages, list):
                return

            valid = [
                item for item in messages
                if isinstance(item, dict)
                and item.get("role") in ("user", "assistant", "system")
                and isinstance(item.get("content"), str)
            ]

            if valid and valid[0].get("role") == "system":
                valid = valid[1:]

            self.new_session("Імпортована розмова")
            self.messages.extend(valid)
            self.save()
            print("[Memory] Стару історію перенесено до системи сесій.")
        except (OSError, json.JSONDecodeError, AttributeError):
            print("[Memory] Не вдалося перенести стару історію.")

    def _save_state(self):
        self._atomic_write(self.state_path, {"active_id": self.active_id})

    def _load_active_session(self):
        if self.active_id not in self.sessions:
            self.active_id = next(iter(self.sessions))

        session = self.sessions[self.active_id]
        self.messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *[
                item for item in session["messages"]
                if item.get("role") != "system"
            ],
        ]
        self._save_state()

    def _persist_active(self):
        if not self.active_id:
            return

        session = self.sessions[self.active_id]
        session["messages"] = [
            item for item in self.messages
            if item.get("role") != "system"
        ]
        session["updated_at"] = self._now()

        if session["messages"] and session["title"] == "Нова розмова":
            first = next(
                (m["content"] for m in session["messages"]
                 if m.get("role") == "user"),
                None,
            )
            if first:
                session["title"] = first[:48].strip()

        self._atomic_write(
            self._session_path(self.active_id),
            session,
        )

    def save(self):
        self._persist_active()

    def add(self, role, content):
        self.messages.append({"role": role, "content": content})
        self.save()

    def remove_last(self):
        if len(self.messages) > 1:
            self.messages.pop()
            self.save()

    def reset(self):
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.save()

    def new_session(self, title="Нова розмова"):
        session_id = uuid.uuid4().hex
        now = self._now()

        self.sessions[session_id] = {
            "id": session_id,
            "title": str(title)[:80],
            "created_at": now,
            "updated_at": now,
            "messages": [],
        }

        self.active_id = session_id
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self._persist_active()
        self._save_state()
        return session_id

    def activate_session(self, session_id):
        if session_id not in self.sessions:
            raise KeyError(f"Сесію не знайдено: {session_id}")

        self._persist_active()
        self.active_id = session_id
        self._load_active_session()
        return session_id

    def delete_session(self, session_id):
        if session_id not in self.sessions:
            raise KeyError(f"Сесію не знайдено: {session_id}")

        if len(self.sessions) <= 1:
            raise ValueError("Не можна видалити останню сесію.")

        was_active = session_id == self.active_id

        self._session_path(session_id).unlink(missing_ok=True)
        del self.sessions[session_id]

        if was_active:
            self.active_id = max(
                self.sessions,
                key=lambda item: self.sessions[item]["updated_at"],
            )
            self._load_active_session()

        self._save_state()
        return self.active_id

    def current_messages(self):
        return [
            item for item in self.messages
            if item.get("role") != "system"
        ]

    def list_sessions(self):
        result = []

        for session in self.sessions.values():
            result.append({
                "id": session["id"],
                "title": session["title"],
                "created_at": session["created_at"],
                "updated_at": session["updated_at"],
                "message_count": len(session["messages"]),
                "active": session["id"] == self.active_id,
            })

        return sorted(
            result,
            key=lambda item: item["updated_at"],
            reverse=True,
        )

    def set_shared_history(self, enabled):
        self.shared_history = bool(enabled)
        self._save_settings()

    def get_messages(self):
        system = {"role": "system", "content": SYSTEM_PROMPT}

        current = [
            item for item in self.messages
            if item.get("role") != "system"
        ]

        if not self.shared_history:
            return [system, *current[-40:]]

        other_messages = []

        for session_id, session in self.sessions.items():
            if session_id == self.active_id:
                continue

            other_messages.extend(session["messages"][-6:])

        other_messages.sort(
            key=lambda item: item.get("timestamp", "")
        )

        return [system, *other_messages[-12:], *current[-40:]]
