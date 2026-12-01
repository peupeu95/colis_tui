import unittest

from colis_tui.carriers.dpd import parse_trace_page
from colis_tui.carriers.laposte import parse_suivi_unifie
from colis_tui.detect import detect_carrier

GEopost_OK = [
    {
        "returnCode": 200,
        "shipment": {
            "product": "geopost",
            "isFinal": False,
            "currentState": {"code": "TR1", "shortLabel": "Colis en cours d'acheminement"},
            "event": [
                {"date": "2026-12-01T06:30:00+01:00", "label": "Colis en cours de livraison", "code": "DLO"},
                {"date": "2026-11-28T09:12:00+01:00", "label": "Colis pris en charge par DPD", "code": "ACC"},
            ],
        },
    }
]

TRACE_OK = """
<html><body>
<ul class="tableInfosAR"><li>Produit</li><li>DPD Predict</li><li>Date de livraison prevue</li><li>04/12/2026</li></ul>
<table>
<tr id="ligneTableTrace1"><td>01/12/2026</td><td>08:27</td><td>Colis en cours de livraison</td><td>Agence de Paris</td></tr>
<tr id="ligneTableTrace2"><td>30/11/2026</td><td>21:05</td><td>Colis expedie depuis le hub</td><td>Hub Lyon</td></tr>
<tr id="ligneTableTrace3"><td>28/11/2026</td><td>09:12</td><td>Colis pris en charge par DPD</td></tr>
</table>
</body></html>
"""

TRACE_DELIVERED = """
<html><body>
<table>
<tr id="ligneTableTrace9"><td>02/12/2026</td><td>11:05</td><td>Colis livre au destinataire</td><td>Paris 95400</td></tr>
<tr id="ligneTableTrace1"><td>01/12/2026</td><td>08:27</td><td>Colis en cours de livraison</td></tr>
</table>
</body></html>
"""

TRACE_UNKNOWN = "<html><body><div>Ce numero de colis est inconnu de nos systemes.</div></body></html>"

TRACE_CF = "<html><head><title>Just a moment...</title><script src='https://challenges.cloudflare.com/...'></script></head></html>"


class DpdTraceParseTest(unittest.TestCase):
    def test_events_sorted(self):
        r = parse_trace_page(TRACE_OK, "13299367952653")
        self.assertIsNone(r.error)
        self.assertEqual(len(r.events), 3)
        self.assertEqual(r.events[0].label, "Colis pris en charge par DPD")
        self.assertEqual(r.events[-1].label, "Colis en cours de livraison")
        self.assertEqual(r.events[-1].when.day, 1)
        self.assertEqual(r.events[-1].when.hour, 8)
        self.assertEqual(r.events[-1].place, "Agence de Paris")
        self.assertEqual(r.status, "Colis en cours de livraison")
        self.assertFalse(r.delivered)
        self.assertEqual(r.estimated_delivery, "04/12/2026")

    def test_delivered(self):
        r = parse_trace_page(TRACE_DELIVERED, "13299367952653")
        self.assertIsNone(r.error)
        self.assertTrue(r.delivered)
        self.assertEqual(r.events[-1].label, "Colis livre au destinataire")

    def test_unknown(self):
        r = parse_trace_page(TRACE_UNKNOWN, "00000000000000")
        self.assertIsNotNone(r.error)
        self.assertIn("inconnu", r.error)

    def test_cloudflare(self):
        r = parse_trace_page(TRACE_CF, "13299367952653")
        self.assertIsNotNone(r.error)
        self.assertIn("Cloudflare", r.error)
        self.assertIn("trace.dpd.fr", r.error)
        self.assertIn("my.dpd.fr", r.error)
        self.assertIn("dpdgroup.com", r.error)

    def test_no_rows(self):
        r = parse_trace_page("<html><body><p>rien</p></body></html>", "13299367952653")
        self.assertIsNotNone(r.error)


class DpdViaLaPosteTest(unittest.TestCase):
    def test_geopost_product_parsed(self):
        r = parse_suivi_unifie(GEopost_OK, "13299367952653", "dpd")
        self.assertIsNone(r.error)
        self.assertEqual(r.carrier, "dpd")
        self.assertEqual(len(r.events), 2)
        self.assertEqual(r.events[-1].label, "Colis en cours de livraison")
        self.assertEqual(r.status, "Colis en cours d'acheminement")


class DpdDetectTest(unittest.TestCase):
    def test_14_digits_is_dpd(self):
        self.assertEqual(detect_carrier("13299367952653"), "dpd")

    def test_8_digits_still_mondial(self):
        self.assertEqual(detect_carrier("13496734"), "mondial_relay")

    def test_colissimo_still_works(self):
        self.assertEqual(detect_carrier("6A12345678901"), "colissimo")


if __name__ == "__main__":
    unittest.main()
