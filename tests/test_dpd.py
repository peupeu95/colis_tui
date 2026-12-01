import unittest

from colis_tui.carriers.dpd import parse_dpd_payload
from colis_tui.detect import detect_carrier

PAYLOAD_OK = {
    "parcelList": {
        "incoming": [
            {
                "parcelNumber": "01629100000001",
                "shipment": {
                    "status": "IN_TRANSIT",
                    "deliveryDate": "2026-12-04",
                    "deliveryTimeFrom": "08:00",
                    "deliveryTimeTo": "12:00",
                    "history": [
                        {"date": "2026-12-01T06:30:00+01:00", "label": "Out for delivery", "location": "Paris"},
                        {"date": "2026-11-28T09:12:00+01:00", "label": "Parcel accepted at depot", "location": "Lyon"},
                        {"date": "2026-11-30T21:05:00+01:00", "label": "In transit", "location": "Hub Paris"},
                    ],
                },
            }
        ],
        "sending": [],
    },
    "viewType": "FOUND",
}

PAYLOAD_DELIVERED = {
    "parcelList": {
        "incoming": [
            {
                "parcelNumber": "01629100000002",
                "shipment": {
                    "status": "DELIVERED",
                    "history": [{"date": "01/12/2026 11:05", "label": "Delivered to recipient", "location": "Paris 75001"}],
                },
            }
        ]
    }
}

PAYLOAD_NOT_FOUND = {"viewType": "NOT_FOUND", "parcelList": {"incoming": [], "sending": []}}


class DpdParseTest(unittest.TestCase):
    def test_events_sorted_and_status(self):
        r = parse_dpd_payload(PAYLOAD_OK, "01629100000001")
        self.assertIsNone(r.error)
        self.assertEqual(len(r.events), 3)
        self.assertEqual(r.events[0].label, "Parcel accepted at depot")
        self.assertEqual(r.events[-1].label, "Out for delivery")
        self.assertEqual(r.events[-1].when.hour, 6)
        self.assertEqual(r.events[-1].place, "Paris")
        self.assertEqual(r.status, "IN_TRANSIT")
        self.assertFalse(r.delivered)
        self.assertIn("2026-12-04", r.estimated_delivery)

    def test_delivered(self):
        r = parse_dpd_payload(PAYLOAD_DELIVERED, "01629100000002")
        self.assertIsNone(r.error)
        self.assertTrue(r.delivered)
        self.assertEqual(r.events[-1].label, "Delivered to recipient")
        self.assertIsNone(r.estimated_delivery)

    def test_not_found(self):
        r = parse_dpd_payload(PAYLOAD_NOT_FOUND, "01629100000000")
        self.assertIsNotNone(r.error)
        self.assertIn("inconnu", r.error)

    def test_no_parcel(self):
        r = parse_dpd_payload({"parcelList": {"incoming": []}}, "01629100000000")
        self.assertIsNotNone(r.error)


class DpdDetectTest(unittest.TestCase):
    def test_14_digits_is_dpd(self):
        self.assertEqual(detect_carrier("01629100000001"), "dpd")

    def test_8_digits_still_mondial(self):
        self.assertEqual(detect_carrier("13496734"), "mondial_relay")

    def test_colissimo_still_works(self):
        self.assertEqual(detect_carrier("6A12345678901"), "colissimo")


if __name__ == "__main__":
    unittest.main()
