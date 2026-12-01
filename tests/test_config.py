import json
import tempfile
import unittest
from pathlib import Path

from colis_tui.config import append_parcel, load_config, remove_parcel
from colis_tui.models import Parcel

TOML_SAMPLE = """
[settings]
refresh_seconds = 120
last_events = 5

[[parcels]]
label = "Vinted - robe"
carrier = "vinted_go"
number = "6A12345678901"

[[parcels]]
carrier = "mondial_relay"
number = "12345678"
cp = "75001"
"""


class ConfigTest(unittest.TestCase):
    def test_load_toml(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.toml"
            p.write_text(TOML_SAMPLE, encoding="utf-8")
            cfg = load_config(p)
            self.assertEqual(cfg.settings.refresh_seconds, 120)
            self.assertEqual(cfg.settings.last_events, 5)
            self.assertEqual(len(cfg.parcels), 2)
            self.assertEqual(cfg.parcels[0].label, "Vinted - robe")
            self.assertEqual(cfg.parcels[1].cp, "75001")

    def test_load_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            p.write_text(json.dumps({"settings": {"last_events": 2}, "parcels": [{"number": "12345678", "carrier": "mondial_relay", "cp": "69001"}]}), encoding="utf-8")
            cfg = load_config(p)
            self.assertEqual(cfg.settings.last_events, 2)
            self.assertEqual(cfg.parcels[0].number, "12345678")

    def test_append_toml_then_load(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.toml"
            append_parcel(p, Parcel(number="6A12345678901", carrier="auto", label="Test"))
            append_parcel(p, Parcel(number="12345678", carrier="mondial_relay", cp="75001"))
            cfg = load_config(p)
            self.assertEqual(len(cfg.parcels), 2)
            self.assertEqual(cfg.parcels[1].cp, "75001")
            self.assertEqual(cfg.settings.last_events, 3)

    def test_append_json_then_load(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            append_parcel(p, Parcel(number="12345678", carrier="mondial_relay", cp="75001", label="MR"))
            cfg = load_config(p)
            self.assertEqual(len(cfg.parcels), 1)
            self.assertEqual(cfg.parcels[0].label, "MR")

    def test_remove_toml(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.toml"
            p.write_text(TOML_SAMPLE, encoding="utf-8")
            self.assertTrue(remove_parcel(p, 0))
            cfg = load_config(p)
            self.assertEqual(len(cfg.parcels), 1)
            self.assertEqual(cfg.parcels[0].number, "12345678")
            self.assertFalse(remove_parcel(p, 5))


if __name__ == "__main__":
    unittest.main()
