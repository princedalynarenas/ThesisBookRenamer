import os
import tempfile
import unittest

from cache import AnalysisCache


class TestAnalysisCache(unittest.TestCase):
    def test_set_get_and_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "test.db")
            cache = AnalysisCache(db_path=db_path)

            # Missing entry returns None
            self.assertIsNone(cache.get("abc123", "gemini-3.5-flash-lite"))

            # Store and retrieve
            sample = {"category": "front_cover", "year": "2024", "author": "TEST AUTHOR", "confidence": 0.95}
            cache.set("abc123", "gemini-3.5-flash-lite", sample)
            self.assertEqual(cache.get("abc123", "gemini-3.5-flash-lite"), sample)

            # Different model name returns None
            self.assertIsNone(cache.get("abc123", "other-model"))

            # Overwrite existing hash
            updated = {"category": "spine", "surname": "TEST", "initials": "A.", "copies": 2, "confidence": 0.9}
            cache.set("abc123", "gemini-3.5-flash-lite", updated)
            self.assertEqual(cache.get("abc123", "gemini-3.5-flash-lite"), updated)


if __name__ == "__main__":
    unittest.main()
