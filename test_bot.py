"""Unit tests for the Meridian Carry Compass sizing/signal/hours logic."""

import math
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from bot import market_open, signal_and_vol, target_weights

NY = ZoneInfo("America/New_York")


class Weights(unittest.TestCase):
    def test_gross_normalised_and_capped(self):
        signals = {"EUR-USD.KRAKEN": (2.0, 0.0004),
                   "GBP-USD.KRAKEN": (-1.0, 0.0006),
                   "AUD-USD.KRAKEN": (0.2, 0.0005),
                   "USD-CAD.KRAKEN": (-0.1, 0.0003),
                   "USD-CHF.KRAKEN": (0.8, 0.0004)}
        w = target_weights(signals, gross=0.80, max_pair=0.30)
        self.assertAlmostEqual(sum(abs(v) for v in w.values()), 0.80, places=6)
        self.assertTrue(all(abs(v) <= 0.30 + 1e-9 for v in w.values()))
        self.assertGreater(w["EUR-USD.KRAKEN"], 0)
        self.assertLess(w["GBP-USD.KRAKEN"], 0)

    def test_signal_direction(self):
        up = [1.0 * (1.0004 ** i) for i in range(80)]
        down = [1.0 * (0.9996 ** i) for i in range(80)]
        self.assertGreater(signal_and_vol(up)[0], 0.5)
        self.assertLess(signal_and_vol(down)[0], -0.5)

    def test_market_hours(self):
        # Monday Dec 28 2026 10:00 NY: open.
        self.assertTrue(market_open(datetime(2026, 12, 28, 10, 0, tzinfo=NY)))
        # Sunday Dec 27 13:00 NY: closed until 17:00.
        self.assertFalse(market_open(datetime(2026, 12, 27, 13, 0, tzinfo=NY)))
        self.assertTrue(market_open(datetime(2026, 12, 27, 18, 0, tzinfo=NY)))
        # New Year closure: Fri Jan 1 2027 noon NY closed, Sun Jan 3 18:00 open.
        self.assertFalse(market_open(datetime(2027, 1, 1, 12, 0, tzinfo=NY)))
        self.assertTrue(market_open(datetime(2027, 1, 3, 18, 0, tzinfo=NY)))
        # Daily rollover pause.
        self.assertFalse(market_open(datetime(2026, 12, 29, 17, 5, tzinfo=NY)))


if __name__ == "__main__":
    unittest.main()
