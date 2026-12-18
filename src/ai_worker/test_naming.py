import unittest
from naming import build_front_cover_filename, build_spine_filename


class TestNaming(unittest.TestCase):
    def test_front_cover_valid(self):
        res = build_front_cover_filename("2021", "Joyce C. Rosanes", ".jpg")
        self.assertTrue(res.valid)
        self.assertEqual(res.filename, "2021 - Joyce C. Rosanes.jpg")

    def test_front_cover_missing_year(self):
        res = build_front_cover_filename(None, "Joyce C. Rosanes", "jpg")
        self.assertFalse(res.valid)
        self.assertIsNone(res.filename)

    def test_front_cover_invalid_chars(self):
        res = build_front_cover_filename("2023", "Maria: Cruz / Jr.", "png")
        self.assertTrue(res.valid)
        self.assertEqual(res.filename, "2023 - Maria Cruz Jr.png")

    def test_spine_valid(self):
        res = build_spine_filename("Jupiter", "S.Z.J.", 5, "jpg")
        self.assertTrue(res.valid)
        self.assertEqual(res.filename, "JUPITER, S.Z.J. - 5 COPIES.jpg")

    def test_spine_missing_copies(self):
        res = build_spine_filename("Jupiter", "S.Z.J.", None, "jpg")
        self.assertFalse(res.valid)
        self.assertIsNone(res.filename)


if __name__ == "__main__":
    unittest.main()
