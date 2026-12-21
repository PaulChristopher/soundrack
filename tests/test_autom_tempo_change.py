""" Automated test: Timing of heartbeat and player, also after a change of speed or rhythm length

Needs no sound device and no waiting: The clock and the sleep function are simulated.
Run with "python -m unittest test_autom_tempo_change -v" inside the directory /tests

"""
import threading
import types
import unittest
from unittest import mock

from soundrack import percussion_machine
from soundrack.percussion_machine import PercussionMachine


class FakeClock:
    """Simulated time: sleep() returns immediately but moves the clock forward"""
    def __init__(self):
        self.now = 100.0
        self.oversleep = 0.0    # Each sleep takes that much longer than requested

    def perf_counter(self):
        self.now += 0.000001    # Reading the clock takes a little time, too
        return self.now

    def sleep(self, seconds):
        self.now += max(seconds, 0) + self.oversleep


def make_rhythm(length):
    """One pulse (-1) per beat, followed by the empty end marker"""
    beats = [((str(beat), [-1] if beat <= length else []), 0 if beat == 1 else 1.0)
             for beat in range(1, length + 2)]
    return types.SimpleNamespace(meta={'length': length}, beats=beats)


class TempoChangeTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        for patcher in (
            mock.patch.object(percussion_machine, 'time', self.clock),
            mock.patch.object(percussion_machine, 'precision_timer', self.clock),
            mock.patch.object(PercussionMachine, '_start_heart_beat'),  # Do not start any threads
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.pm = PercussionMachine(mock.Mock())
        self.pm.set_speed_ext(0.5)  # 120 bpm
        self.pm._rhythms = {0: make_rhythm(4), 1: make_rhythm(8)}
        self.pulses = []            # Points in time of all pulses
        self.callback_cost = {}     # Pulse number: Time the event callback takes
        self.default_cost = 0.0
        self.actions = {}           # Pulse number: Function to call at this pulse
        self.pm._send_event = self.on_event

    def on_event(self, event):
        if event['type'] != 'pulse':
            return
        self.pulses.append(self.clock.now)
        count = len(self.pulses)
        if count > 1000:
            raise RuntimeError("Pulses do not stop")
        self.clock.now += self.callback_cost.get(count, self.default_cost)
        if count in self.actions:
            self.actions[count]()

    def run_heartbeat(self, pulses):
        stop = threading.Event()
        self.actions[pulses] = stop.set
        self.pm._heart_beat(stop)

    def run_player(self, pulses):
        self.actions[pulses] = lambda: setattr(self.pm, 'rhythm', -1)
        self.pm.rhythm = 0
        self.pm._player()

    def assert_intervals(self, expected):
        intervals = [b - a for a, b in zip(self.pulses, self.pulses[1:])]
        self.assertEqual(len(intervals), len(expected))
        for i, (interval, target) in enumerate(zip(intervals, expected)):
            self.assertAlmostEqual(interval, target, delta=0.001, msg=f"interval no. {i}")

    def test_heartbeat_speed_change(self):
        self.actions[5] = lambda: self.pm.set_speed_ext(0.25)
        self.run_heartbeat(20)
        self.assert_intervals([0.5]*4 + [0.25]*15)

    def test_player_speed_change(self):
        self.actions[6] = lambda: self.pm.set_speed_ext(0.25)  # In the middle of the second cycle
        self.run_player(24)
        self.assert_intervals([0.5]*5 + [0.25]*18)

    def test_player_change_to_different_length(self):
        self.actions[6] = lambda: setattr(self.pm, 'rhythm_new', 1)  # Starts after the second cycle
        self.run_player(8 + 4*8)
        self.assert_intervals([0.5]*(8 + 4*8 - 1))

    def test_heartbeat_is_steady_with_slow_callback(self):
        self.default_cost = 0.010
        self.run_heartbeat(100)
        self.assert_intervals([0.5]*99)

    def test_player_is_steady_with_slow_callback(self):
        self.default_cost = 0.010
        self.run_player(100)
        self.assert_intervals([0.5]*99)

    def test_no_drift_if_sleep_takes_too_long(self):
        self.clock.oversleep = 0.002
        for run in (self.run_heartbeat, self.run_player):
            with self.subTest(run.__name__):
                self.pulses.clear()
                self.actions.clear()
                run(1000)
                # Only the very first interval may be longer, the delay must not add up
                self.assertAlmostEqual(self.pulses[-1] - self.pulses[0], 999*0.5, delta=0.003)

    def test_no_burst_after_long_interruption(self):
        """E.g. standby: Missed beats must not be made up for"""
        for run in (self.run_heartbeat, self.run_player):
            with self.subTest(run.__name__):
                self.pulses.clear()
                self.actions.clear()
                self.callback_cost = {3: 60.0}
                run(12)
                self.assert_intervals([0.5]*2 + [60.0] + [0.5]*8)


if __name__ == '__main__':
    unittest.main()
