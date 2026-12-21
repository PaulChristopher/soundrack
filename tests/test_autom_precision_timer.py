""" Automated test: Precise sleep functions

Needs no sound device and takes less than a second.
Run with "python -m unittest test_autom_precision_timer -v" inside the directory /tests

"""
import time
import unittest

from soundrack import precision_timer


class PrecisionTimerTest(unittest.TestCase):
    def assert_duration(self, function, argument, expected):
        """Check the shortest of several runs: A busy computer may delay single runs"""
        durations = []
        for _ in range(10):
            start = time.perf_counter()
            function(argument)
            durations.append(time.perf_counter() - start)
        self.assertGreater(min(durations), expected - 0.001)
        self.assertLess(min(durations), expected + 0.005)

    def test_sleep_float(self):
        self.assert_duration(precision_timer.sleep, 0.02, 0.02)

    def test_sleep_fraction_of_a_microsecond(self):
        self.assert_duration(precision_timer.sleep, 0.0123456789, 0.0123456789)

    def test_sleep_int(self):
        self.assert_duration(precision_timer.sleep, 0, 0)

    def test_usleep(self):
        self.assert_duration(precision_timer.usleep, 20_000, 0.02)


if __name__ == '__main__':
    unittest.main()
