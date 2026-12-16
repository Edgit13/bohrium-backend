import tempfile
import threading
import time
import unittest
from pathlib import Path

from bohrium.core.assistant import Assistant
from bohrium.core.events import EventHub
from bohrium.core.permissions import PermissionManager
from bohrium.tools import engine as engine_module
from bohrium.tools import filesystem as filesystem_module
from bohrium.tools.internet import (
    InternetTool,
    extract_page_text,
    parse_bing_rss,
    validate_public_url,
)
from bohrium.tools.engine import ToolEngine


class PermissionManagerTests(unittest.TestCase):
    def test_approval_flow_publishes_events(self):
        hub = EventHub()
        manager = PermissionManager(event_hub=hub, timeout=5)
        result = {}

        def requester():
            result["decision"] = manager.request(
                request_id="req-1",
                session_id="ses-1",
                tool="filesystem",
                action="read_file",
                description="Read a file outside the workspace",
                path="/etc/hosts",
                requested_path="/etc/hosts",
            )

        thread = threading.Thread(target=requester)
        thread.start()

        deadline = time.time() + 2
        event = None
        while time.time() < deadline:
            events = [
                item for item in hub.recent()
                if item["type"] == "permission_request"
            ]
            if events:
                event = events[-1]
                break
            time.sleep(0.01)

        self.assertIsNotNone(event)
        self.assertEqual(event["request_id"], "req-1")
        self.assertEqual(event["tool"], "filesystem")
        self.assertEqual(manager.pending_count(), 1)

        manager.resolve(event["permission_id"], True)
        thread.join(timeout=2)

        self.assertEqual(result["decision"], (True, "user"))
        self.assertEqual(manager.pending_count(), 0)
        self.assertEqual(hub.recent()[-1]["type"], "permission_resolved")
        self.assertTrue(hub.recent()[-1]["approved"])

    def test_timeout_denies_request(self):
        manager = PermissionManager(timeout=0.05)
        approved, reason = manager.request(
            request_id="req-2",
            tool="filesystem",
            action="write_file",
            description="Modify a file outside the workspace",
        )
        self.assertFalse(approved)
        self.assertEqual(reason, "timeout")
        self.assertEqual(manager.pending_count(), 0)

    def test_resolve_unknown_permission_raises(self):
        manager = PermissionManager(timeout=0.05)
        with self.assertRaises(KeyError):
            manager.resolve("0" * 32, True)


class OutsideWorkspacePermissionTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)
        self.sandbox = self.root / "sandbox"
        self.sandbox.mkdir()
        self.outside = self.root / "outside.txt"
        self.outside.write_text("secret", encoding="utf-8")

        self._original_root = filesystem_module.SANDBOX_ROOT
        filesystem_module.SANDBOX_ROOT = self.sandbox.resolve()

        self.hub = EventHub()
        self.manager = PermissionManager(event_hub=self.hub, timeout=0.2)
        self.engine = ToolEngine(permission_manager=self.manager)

    def tearDown(self):
        filesystem_module.SANDBOX_ROOT = self._original_root
        self._temp.cleanup()

    def test_inside_sandbox_requires_no_permission(self):
        result = self.engine.execute({
            "name": "filesystem",
            "arguments": {
                "action": "create_file",
                "path": "notes/hello.txt",
                "content": "hi",
            },
        })
        self.assertTrue(result["success"])
        self.assertFalse(any(
            event["type"] == "permission_request"
            for event in self.hub.recent()
        ))
        self.assertTrue((self.sandbox / "notes" / "hello.txt").is_file())

    def test_outside_read_requires_approval_and_denies(self):
        def deny_soon():
            deadline = time.time() + 2
            while time.time() < deadline:
                events = [
                    item for item in self.hub.recent()
                    if item["type"] == "permission_request"
                ]
                if events:
                    self.manager.resolve(events[-1]["permission_id"], False)
                    return
                time.sleep(0.01)

        thread = threading.Thread(target=deny_soon)
        thread.start()

        result = self.engine.execute(
            {
                "name": "filesystem",
                "arguments": {
                    "action": "read_file",
                    "path": str(self.outside),
                },
            },
            request_id="req-deny",
            session_id="ses-1",
        )
        thread.join(timeout=2)

        self.assertFalse(result["success"])
        self.assertTrue(result["permission_denied"])

    def test_outside_read_allowed_after_approval(self):
        def approve_soon():
            deadline = time.time() + 2
            while time.time() < deadline:
                events = [
                    item for item in self.hub.recent()
                    if item["type"] == "permission_request"
                ]
                if events:
                    self.manager.resolve(events[-1]["permission_id"], True)
                    return
                time.sleep(0.01)

        thread = threading.Thread(target=approve_soon)
        thread.start()

        result = self.engine.execute(
            {
                "name": "filesystem",
                "arguments": {
                    "action": "read_file",
                    "path": str(self.outside),
                },
            },
            request_id="req-allow",
            session_id="ses-1",
        )
        thread.join(timeout=2)

        self.assertTrue(result["success"])
        self.assertEqual(result["result"], "secret")

    def test_outside_without_manager_is_denied(self):
        engine = ToolEngine(permission_manager=None)
        result = engine.execute({
            "name": "filesystem",
            "arguments": {
                "action": "read_file",
                "path": str(self.outside),
            },
        })
        self.assertFalse(result["success"])
        self.assertTrue(result["permission_denied"])


class ToolSourceTests(unittest.TestCase):
    def test_search_sources_are_deduplicated(self):
        result = {
            "success": True,
            "result": {
                "success": True,
                "results": [
                    {
                        "title": "Python",
                        "url": "https://python.org/",
                    },
                    {
                        "title": "Python again",
                        "url": "https://python.org/",
                    },
                    {
                        "title": "Docs",
                        "url": "https://docs.python.org/3/",
                    },
                ],
            },
        }

        sources = Assistant._tool_sources("internet", result)

        self.assertEqual(
            sources,
            [
                {"title": "Python", "url": "https://python.org/"},
                {
                    "title": "Docs",
                    "url": "https://docs.python.org/3/",
                },
            ],
        )

    def test_fetch_source_is_reported(self):
        result = {
            "success": True,
            "result": {
                "success": True,
                "url": "https://example.com/page",
                "title": "Example",
                "content": "hello",
            },
        }

        sources = Assistant._tool_sources("internet", result)

        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["url"], "https://example.com/page")
        self.assertEqual(sources[0]["title"], "Example")

    def test_non_internet_tools_have_no_sources(self):
        result = {
            "success": True,
            "result": {"success": True, "path": "notes.txt"},
        }

        self.assertEqual(
            Assistant._tool_sources("filesystem", result),
            [],
        )


class InternetToolTests(unittest.TestCase):
    def test_validate_public_url_rejects_local_and_private(self):
        for url in (
            "http://127.0.0.1/",
            "http://localhost:9932/api",
            "http://10.0.0.1/",
            "http://192.168.1.1/",
            "http://169.254.169.254/latest/meta-data",
            "http://[::1]/",
            "ftp://example.com/file",
            "https://user:pass@example.com/",
            "https://example.com:8443/",
            "file:///etc/passwd",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    validate_public_url(url)

    def test_extract_page_text_skips_script_and_keeps_title(self):
        title, text = extract_page_text(
            "<html><head><title>Hello &amp; welcome</title>"
            "<script>alert(1)</script><style>body{}</style></head>"
            "<body><article><h1>Heading</h1>"
            "<p>First <b>paragraph</b>.</p></article></body></html>"
        )
        self.assertEqual(title, "Hello & welcome")
        self.assertIn("Heading", text)
        self.assertIn("First paragraph.", text)
        self.assertNotIn("alert", text)

    def test_parse_bing_rss(self):
        xml = """<?xml version="1.0"?>
        <rss><channel>
          <item>
            <title>Python &amp; docs</title>
            <link>https://docs.python.org/3/</link>
            <description>Official &lt;b&gt;docs&lt;/b&gt;</description>
          </item>
          <item>
            <title>Bad</title>
            <link>javascript:alert(1)</link>
            <description>Skipped</description>
          </item>
        </channel></rss>"""
        results = parse_bing_rss(xml, limit=5)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["title"], "Python & docs")
        self.assertEqual(results[0]["url"], "https://docs.python.org/3/")
        self.assertEqual(results[0]["snippet"], "Official docs")

    def test_search_rejects_empty_query(self):
        tool = InternetTool()
        with self.assertRaises(ValueError):
            tool.search("   ")


if __name__ == "__main__":
    unittest.main()
