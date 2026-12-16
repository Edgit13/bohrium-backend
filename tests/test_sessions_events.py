import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bohrium.core.events import EventHub


class EventHubTests(unittest.TestCase):
    def test_publish_and_subscribe(self):
        hub = EventHub()
        q = hub.subscribe()
        event = hub.publish("analysis_started", step=1)
        self.assertEqual(q.get_nowait()["id"], event["id"])
        self.assertEqual(hub.recent()[0]["type"], "analysis_started")
        hub.unsubscribe(q)


if __name__ == "__main__":
    unittest.main()
