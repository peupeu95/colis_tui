import unittest

from colis_tui.detect import clean_number, detect_carrier


class DetectTest(unittest.TestCase):
    def test_mondial_relay_8_digits(self):
        self.assertEqual(detect_carrier("12345678"), "mondial_relay")
        self.assertEqual(detect_carrier("00 123 456"), "mondial_relay")

    def test_colissimo_13_chars(self):
        self.assertEqual(detect_carrier("6A12345678901"), "colissimo")
        self.assertEqual(detect_carrier("6h 1234 5678 901"), "colissimo")

    def test_s10_fr(self):
        self.assertEqual(detect_carrier("RR123456789FR"), "colissimo")

    def test_chronopost_long(self):
        self.assertEqual(detect_carrier("001234567890123"), "chronopost")

    def test_unknown(self):
        self.assertIsNone(detect_carrier("ABC"))
        self.assertIsNone(detect_carrier(""))

    def test_clean(self):
        self.assertEqual(clean_number(" 6a-1234.5678 901 "), "6A12345678901")


if __name__ == "__main__":
    unittest.main()
