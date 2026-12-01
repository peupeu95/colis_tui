import io
import unittest
from contextlib import redirect_stdout

from colis_tui.cli import main
from colis_tui.demo import demo_config, demo_results
from colis_tui.models import Event, Parcel, TrackingResult
from colis_tui.report import format_report


class ReportTest(unittest.TestCase):
    def test_last_events_marked(self):
        parcel = Parcel(number="6A12345678901", carrier="colissimo", label="Test")
        result = demo_results()[0]
        text = format_report(parcel, result, last=3)
        self.assertIn("3 dernière(s) étape(s) sur 5", text)
        self.assertEqual(text.count("\n   » "), 3)
        self.assertIn("livré", text.lower())

    def test_error_report(self):
        parcel = Parcel(number="00000000", carrier="mondial_relay")
        result = TrackingResult(carrier="mondial_relay", number="00000000", error="numéro inconnu")
        text = format_report(parcel, result, last=3)
        self.assertIn("erreur", text)

    def test_show_all(self):
        parcel = Parcel(number="6A12345678901", carrier="colissimo")
        text = format_report(parcel, demo_results()[0], last=3, show_all=True)
        self.assertIn("historique complet (5 étape(s))", text)
        self.assertEqual(text.count("\n   » "), 3)


class CliDemoTest(unittest.TestCase):
    def test_once_demo(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo", "--once"])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("Vinted — robe bleue", out)
        self.assertIn("mondial_relay", out)
        self.assertIn("vinted_go → colissimo", out)
        self.assertIn("\n   » ", out)

    def test_once_demo_all(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo", "--once", "--all", "--last", "2"])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertEqual(out.count("\n   » "), 2 * len(demo_config().parcels))

    def test_track_demo(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo", "track", "6A12345678901", "--carrier", "colissimo"])
        self.assertEqual(rc, 0)
        self.assertIn("statut", buf.getvalue())

    def test_list_empty(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--config", "/nonexistent/config.toml", "list"])
        self.assertEqual(rc, 0)
        self.assertIn("aucun colis", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
