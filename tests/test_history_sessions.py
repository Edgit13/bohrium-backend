import tempfile
import unittest
from pathlib import Path

import bohrium.memory.history as history_module


class ConversationHistoryTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self._original = history_module.CONVERSATIONS_DIR
        history_module.CONVERSATIONS_DIR = Path(self._temp.name)
        self.history = history_module.ConversationHistory()

    def tearDown(self):
        history_module.CONVERSATIONS_DIR = self._original
        self._temp.cleanup()

    def test_delete_inactive_session_keeps_active(self):
        first = self.history.new_session("Перша")
        self.history.add("user", "привіт")
        second = self.history.new_session("Друга")
        self.history.add("user", "ще привіт")

        active = self.history.delete_session(first)

        self.assertEqual(active, second)
        self.assertNotIn(first, self.history.sessions)
        self.assertFalse(self.history._session_path(first).exists())

    def test_delete_active_switches_to_most_recent_other_session(self):
        older = self.history.new_session("Старіша")
        self.history.add("user", "старе")
        newer = self.history.new_session("Новіша")
        self.history.add("user", "нове")
        active_third = self.history.new_session("Третя")

        self.history.sessions[older]["updated_at"] = "2027-01-01T00:00:00+02:00"
        self.history.sessions[newer]["updated_at"] = "2027-01-02T00:00:00+02:00"
        self.history.sessions[active_third]["updated_at"] = "2027-01-03T00:00:00+02:00"

        active = self.history.delete_session(active_third)

        self.assertEqual(active, newer)
        self.assertEqual(self.history.active_id, newer)
        self.assertEqual(
            self.history.current_messages(),
            [{"role": "user", "content": "нове"}],
        )

    def test_delete_rejects_missing_and_last_session(self):
        only = self.history.active_id

        with self.assertRaises(KeyError):
            self.history.delete_session("0" * 32)

        with self.assertRaises(ValueError):
            self.history.delete_session(only)

    def test_shared_history_does_not_leak_into_current_messages(self):
        first = self.history.active_id
        self.history.add("user", "з першої сесії")
        second = self.history.new_session("Друга")
        self.history.add("user", "з другої сесії")
        self.history.set_shared_history(True)

        context_roles = [
            item["content"]
            for item in self.history.get_messages()
            if item.get("role") != "system"
        ]
        current = [
            item["content"] for item in self.history.current_messages()
        ]

        self.assertIn("з першої сесії", context_roles)
        self.assertEqual(current, ["з другої сесії"])
        self.assertEqual(self.history.active_id, second)
        self.assertNotEqual(first, second)


if __name__ == "__main__":
    unittest.main()
