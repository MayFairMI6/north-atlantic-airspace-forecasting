"""PROCEDURAL. Exercise live scheduling without contacting a provider."""
from concurrent.futures import ProcessPoolExecutor
import time
import unittest

from .concurrency import live_slot


def hold_slot(_):
    with live_slot():
        start = time.monotonic()
        time.sleep(.25)
        return start, time.monotonic()


class ConcurrencyTest(unittest.TestCase):
    def test_process_limit(self):
        with ProcessPoolExecutor(max_workers=6) as workers:
            intervals = list(workers.map(hold_slot, range(12)))
        peak = max(sum(start <= t < end for start, end in intervals) for t, _ in intervals)
        self.assertEqual(peak, 3)
