import curses
import tempfile
import unittest
from pathlib import Path

from colis_tui.config import load_config
from colis_tui.demo import demo_config
from colis_tui.models import Config
from colis_tui.tui import TuiApp


def type_text(app, text):
    for ch in text:
        app._handle_input(ord(ch))


def finish_add(app, label, carrier_keys, number, cp_keys=""):
    app._start_add()
    type_text(app, label)
    app._handle_input(curses.KEY_ENTER)
    type_text(app, carrier_keys)
    app._handle_input(curses.KEY_ENTER)
    type_text(app, number)
    app._handle_input(curses.KEY_ENTER)
    type_text(app, cp_keys)
    app._handle_input(curses.KEY_ENTER)


class TuiAddInputTest(unittest.TestCase):
    def test_add_flow_completes_and_writes_config(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Config(path=str(Path(d) / "config.toml"))
            app = TuiApp(cfg, demo=False)
            finish_add(app, "Test MR", "", "13496734", "75001")
            self.assertIsNone(app._input)
            reloaded = load_config(Path(cfg.path))
            parcel = reloaded.parcels[-1]
            self.assertEqual(parcel.label, "Test MR")
            self.assertEqual(parcel.carrier, "auto")
            self.assertEqual(parcel.number, "13496734")
            self.assertEqual(parcel.cp, "75001")

    def test_demo_mode_does_not_write_disk(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = demo_config()
            cfg.path = str(Path(d) / "config.toml")
            app = TuiApp(cfg, demo=True)
            n_before = len(app.cfg.parcels)
            finish_add(app, "Demo", "", "13496734")
            self.assertIsNone(app._input)
            self.assertEqual(len(app.cfg.parcels), n_before + 1)
            self.assertFalse(Path(cfg.path).exists())

    def test_empty_number_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Config(path=str(Path(d) / "config.toml"))
            app = TuiApp(cfg, demo=False)
            app._start_add()
            app._handle_input(curses.KEY_ENTER)
            app._handle_input(curses.KEY_ENTER)
            app._handle_input(curses.KEY_ENTER)
            self.assertIsNotNone(app._input)
            self.assertIn("obligatoire", app.message)

    def test_invalid_carrier_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Config(path=str(Path(d) / "config.toml"))
            app = TuiApp(cfg, demo=False)
            app._start_add()
            app._handle_input(curses.KEY_ENTER)
            type_text(app, "dhl")
            app._handle_input(curses.KEY_ENTER)
            self.assertIsNotNone(app._input)
            self.assertIn("transporteur inconnu", app.message)

    def test_backspace_and_escape(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Config(path=str(Path(d) / "config.toml"))
            app = TuiApp(cfg, demo=False)
            app._start_add()
            type_text(app, "abc")
            app._handle_input(curses.KEY_BACKSPACE)
            self.assertEqual(app._input_value(), "ab")
            app._handle_input(27)
            self.assertIsNone(app._input)


if __name__ == "__main__":
    unittest.main()
