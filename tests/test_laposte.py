import unittest

from colis_tui.carriers.laposte import parse_suivi_unifie

COLISSIMO_OK = [
    {
        "returnCode": 200,
        "inputIdShip": "6A12345678901",
        "shipment": {
            "idShip": "6A12345678901",
            "product": "colissimo",
            "isFinal": True,
            "entryDate": "2024-11-09T21:22:52+01:00",
            "deliveryDate": "2024-11-12T11:05:00+01:00",
            "estimDate": "2024-11-12T00:00:00+01:00",
            "currentState": {"code": "DESLIVD", "shortLabel": "Votre colis est livré à l'adresse indiquée."},
            "event": [
                {"date": "2024-11-12T11:05:00+01:00", "label": "Votre colis est livré à l'adresse indiquée.", "group": "DESLIVD"},
                {"date": "2024-11-09T21:22:52+01:00", "label": "Votre colis va bientôt nous être confié !", "group": "EXPANN"},
                {"date": "2024-11-10T09:12:00+01:00", "label": "Votre colis est pris en charge.", "group": "ACHNAT"},
            ],
            "contextData": {"merchantName": "Vinted"},
        },
    }
]

CHRONO_OK = [
    {
        "returnCode": 200,
        "shipment": {
            "product": "chronopost",
            "event": [
                {"date": "2024-11-10T18:02:00+01:00", "label": "Colis pris en charge.", "code": "PC1"},
                {"date": "2024-11-11T06:15:00+01:00", "label": "Colis en livraison.", "code": "MD1"},
            ],
            "currentState": {},
        },
    }
]

NOT_FOUND = [{"returnCode": 404, "returnMessage": "Code tracking introuvable"}]


class LaPosteParseTest(unittest.TestCase):
    def test_colissimo_events_sorted_and_delivered(self):
        r = parse_suivi_unifie(COLISSIMO_OK, "6A12345678901", "colissimo")
        self.assertIsNone(r.error)
        self.assertEqual(r.carrier, "colissimo")
        self.assertTrue(r.delivered)
        self.assertEqual(r.status_code, "DESLIVD")
        self.assertEqual(len(r.events), 3)
        self.assertEqual(r.events[0].code, "EXPANN")
        self.assertEqual(r.events[-1].code, "DESLIVD")
        self.assertIsNotNone(r.events[0].when)
        self.assertIn("laposte.fr", r.url)

    def test_chronopost_product_and_status(self):
        r = parse_suivi_unifie(CHRONO_OK, "AB12345678901FR", "chronopost")
        self.assertIsNone(r.error)
        self.assertEqual(r.carrier, "chronopost")
        self.assertFalse(r.delivered)
        self.assertEqual(r.events[-1].code, "MD1")

    def test_return_code_not_200(self):
        r = parse_suivi_unifie(NOT_FOUND, "6A00000000000", "colissimo")
        self.assertIsNotNone(r.error)
        self.assertIn("non reconnu", r.error)

    def test_empty_payload(self):
        r = parse_suivi_unifie([], "X", "colissimo")
        self.assertIsNotNone(r.error)


if __name__ == "__main__":
    unittest.main()
