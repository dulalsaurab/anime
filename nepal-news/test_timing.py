import unittest
from datetime import datetime, timezone

from morning import due


class Timing(unittest.TestCase):
    def test_trigger(self):
        when = datetime(2026, 12, 30, 0, 15, tzinfo=timezone.utc)
        self.assertFalse(due(when.replace(minute=14), None))
        self.assertTrue(due(when, None))
        self.assertFalse(due(when, when.date()))
        self.assertTrue(due(when.replace(minute=44), None))
        self.assertFalse(due(when.replace(minute=45), None))
