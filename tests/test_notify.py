import json
import tempfile
import threading
import unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from colis_tui.config import load_config
from colis_tui.http import HttpClient
from colis_tui.models import Config, Event, Notifications, Parcel, TrackingResult
from colis_tui.notify import NtfyNotifier, state_path_for


class FakeNtfy(BaseHTTPRequestHandler):
    posts = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        FakeNtfy.posts.append({"path": self.path, "body": body, "headers": dict(self.headers)})
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"id":"x"}')

    def log_message(self, *args):
        pass


def make_result(number="6A12345678901", n_events=3):
    events = [
        Event(when=datetime(2026, 12, 1, 8 + i, 0), label=f"Etape {i}", place="Paris")
        for i in range(n_events)
    ]
    return TrackingResult(
        carrier="colissimo",
        number=number,
        events=events,
        status="En cours",
        url="https://example.test/suivi",
        fetched_at=datetime.now(),
    )


class NotifyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeNtfy)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        FakeNtfy.posts.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state.json"
        cfg = Config(path=str(Path(self.tmp.name) / "config.toml"))
        self.notif = Notifications(enabled=True, url=f"http://127.0.0.1:{self.port}", topic="colis", priority="high")
        self.cfg = cfg
        self.http = HttpClient(timeout=5)
        self.parcel = Parcel(number="6A12345678901", carrier="colissimo", label="Test")

    def tearDown(self):
        self.tmp.cleanup()

    def make_notifier(self):
        return NtfyNotifier(self.notif, self.cfg, http=self.http, state_path=self.state)

    def test_topic_url(self):
        self.assertEqual(self.notif.topic_url(), f"http://127.0.0.1:{self.port}/colis")
        n2 = Notifications(enabled=True, url="http://x:8086/colis-txt")
        self.assertEqual(n2.topic_url(), "http://x:8086/colis-txt")

    def test_first_run_baseline_no_notify(self):
        n = self.make_notifier()
        sent = n.check_and_notify(self.parcel, make_result(n_events=3))
        self.assertEqual(sent, [])
        self.assertEqual(FakeNtfy.posts, [])
        self.assertTrue(self.state.exists())

    def test_new_event_notifies_once(self):
        n = self.make_notifier()
        n.check_and_notify(self.parcel, make_result(n_events=3))
        r = make_result(n_events=4)
        sent = n.check_and_notify(self.parcel, r)
        self.assertEqual(len(sent), 1)
        self.assertEqual(len(FakeNtfy.posts), 1)
        post = FakeNtfy.posts[0]
        self.assertEqual(post["path"], "/colis")
        self.assertIn("Etape 3", post["body"])
        self.assertIn("4 étape(s)", post["body"])
        self.assertIn("Test [colissimo]", post["headers"].get("Title", ""))
        self.assertEqual(post["headers"].get("Priority"), "high")
        self.assertEqual(post["headers"].get("Click"), "https://example.test/suivi")
        sent2 = n.check_and_notify(self.parcel, make_result(n_events=4))
        self.assertEqual(sent2, [])
        self.assertEqual(len(FakeNtfy.posts), 1)

    def test_new_notifier_instance_uses_saved_state(self):
        n = self.make_notifier()
        n.check_and_notify(self.parcel, make_result(n_events=3))
        n2 = self.make_notifier()
        sent = n2.check_and_notify(self.parcel, make_result(n_events=4))
        self.assertEqual(len(sent), 1)
        sent2 = n2.check_and_notify(self.parcel, make_result(n_events=4))
        self.assertEqual(sent2, [])

    def test_disabled_noop(self):
        self.notif.enabled = False
        n = self.make_notifier()
        self.assertFalse(n.active)
        self.assertEqual(n.check_and_notify(self.parcel, make_result()), [])
        self.assertEqual(FakeNtfy.posts, [])

    def test_error_result_noop(self):
        n = self.make_notifier()
        r = make_result()
        r.error = "boom"
        self.assertEqual(n.check_and_notify(self.parcel, r), [])

    def test_state_path_for(self):
        cfg = Config(path="/tmp/x/config.toml")
        self.assertEqual(state_path_for(cfg), Path("/tmp/x/state.json"))

    def test_config_parses_notifications(self):
        p = Path(self.tmp.name) / "config.toml"
        p.write_text(
            '[notifications]\nenabled = true\nurl = "http://192.168.86.31:8086"\ntopic = "colis"\npriority = "high"\n',
            encoding="utf-8",
        )
        cfg = load_config(p)
        self.assertTrue(cfg.notifications.enabled)
        self.assertEqual(cfg.notifications.topic_url(), "http://192.168.86.31:8086/colis")
        self.assertEqual(cfg.notifications.priority, "high")


if __name__ == "__main__":
    unittest.main()
