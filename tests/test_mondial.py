import unittest
from pathlib import Path

from colis_tui.carriers.mondial import parse_mr_json, parse_mr_page

FIXTURES = Path(__file__).parent / "fixtures"

UNKNOWN_PAGE = """
<html><body>
<div class="block-enseignes">
<span style="font-weight:bold;">L'expédition est inconnue<br/>ou<br/>Le service est indisponible actuellement.</span>
</div>
</body></html>
"""

NEED_CP_PAGE = """
<html><body><span id="ctl00_MasterPlace_CustVal_PageValid_01" style="color:Red;">Veuillez renseigner les informations complémentaires.</span></body></html>
"""

RESULT_PAGE = """
<html><body>
<table id="ctl00_MasterPlace_GridSuivi" cellspacing="0" border="0">
<tr><th>Date</th><th>Heure</th><th>Libellé</th><th>Lieu</th></tr>
<tr><td>09/11/2024</td><td>10:03</td><td>Colis pris en charge au point relais</td><td>Point Relais n°12345 - Lille</td></tr>
<tr><td>10/11/2024 02:14</td><td></td><td>Colis arrivé au hub de tri</td><td>Hub MR Lille</td></tr>
<tr><td>11/11/2024</td><td>22:50</td><td>Colis arrivé au point relais de destination</td><td>Point Relais n°67890 - Paris 1er</td></tr>
<tr><td>11/11/2024</td><td>22:51</td><td>Colis disponible pour retrait</td><td>Point Relais n°67890 - Paris 1er</td></tr>
</table>
</body></html>
"""


class MondialParseTest(unittest.TestCase):
    def test_unknown_number(self):
        r = parse_mr_page(UNKNOWN_PAGE, "12345678")
        self.assertIsNotNone(r.error)
        self.assertIn("inconnu", r.error)

    def test_missing_cp_message(self):
        r = parse_mr_page(NEED_CP_PAGE, "12345678")
        self.assertIsNotNone(r.error)
        self.assertIn("code postal", r.error.lower())

    def test_result_rows(self):
        r = parse_mr_page(RESULT_PAGE, "12345678")
        self.assertIsNone(r.error)
        self.assertEqual(len(r.events), 4)
        self.assertEqual(r.events[0].label, "Colis pris en charge au point relais")
        self.assertIn("Lille", r.events[0].place or "")
        self.assertIsNotNone(r.events[1].when)
        self.assertEqual(r.events[1].when.hour, 2)
        self.assertEqual(r.status, "Colis disponible pour retrait")
        self.assertFalse(r.delivered)

    def test_no_events(self):
        r = parse_mr_page("<html><body><p>rien</p></body></html>", "12345678")
        self.assertIsNotNone(r.error)


class MondialJsonTest(unittest.TestCase):
    def test_real_fixture_events(self):
        body = (FIXTURES / "mr_rechercher_ok.json").read_text(encoding="utf-8")
        r = parse_mr_json(body, "13496734")
        self.assertIsNone(r.error)
        self.assertGreaterEqual(len(r.events), 8)
        self.assertEqual(r.events[-1].label, "Colis en route vers le point de livraison")
        self.assertEqual(r.events[-1].when.year, 2026)
        self.assertEqual(r.events[-1].when.month, 12)
        self.assertEqual(r.events[-1].when.day, 1)
        self.assertEqual(r.events[-1].when.hour, 8)
        self.assertEqual(r.events[-1].when.minute, 27)
        self.assertEqual(r.status, "Colis en route vers le point de livraison")
        self.assertFalse(r.delivered)
        labels = [e.label for e in r.events]
        self.assertTrue(any("ROISSY" in lab for lab in labels))
        whens = [e.when for e in r.events]
        self.assertEqual(whens, sorted(whens))

    def test_error_fixture(self):
        body = (FIXTURES / "mr_rechercher_ko.json").read_text(encoding="utf-8")
        r = parse_mr_json(body, "00000000")
        self.assertIsNotNone(r.error)
        self.assertIn("erreur de saisie", r.error)
        self.assertEqual(r.events, [])

    def test_not_json(self):
        r = parse_mr_json("<html>pas json</html>", "12345678")
        self.assertIsNotNone(r.error)


if __name__ == "__main__":
    unittest.main()
