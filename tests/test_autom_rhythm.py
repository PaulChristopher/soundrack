""" Automated test: Loading of rhythm definition files

Needs no sound device.
Run with "python -m unittest test_autom_rhythm -v" inside the directory /tests

"""
import glob
import json
import os
import tempfile
import unittest

from soundrack.percussion_machine import Rhythm

TESTS_DIR = os.path.dirname(os.path.realpath(__file__))


class RhythmTest(unittest.TestCase):
    def load(self, length, beats):
        with tempfile.TemporaryDirectory() as directory:
            file = os.path.join(directory, "0.json")
            with open(file, "w") as f:
                json.dump({"meta": {"length": length}, "beats": beats}, f)
            return Rhythm(file)

    def assert_one_pulse_per_beat(self, rhythm):
        """Pulses (-1) on all main beats, but not on off-beats and not on the end marker"""
        end_marker = rhythm.meta['length'] + 1
        for (position, instrument_beats), _ in rhythm.beats:
            position = float(position)
            expected = 1 if position.is_integer() and position != end_marker else 0
            self.assertEqual(instrument_beats.count(-1), expected, msg=f"beat {position}")

    def test_different_lengths(self):
        for length in (2, 8, 9, 10, 16, 100):
            with self.subTest(length=length):
                rhythm = self.load(length, {"1": [33]})
                positions = [position for (position, _), _ in rhythm.beats]
                self.assertEqual(positions, [str(beat) for beat in range(1, length + 2)])
                self.assertEqual([sleeptime for _, sleeptime in rhythm.beats], [0] + [1.0]*length)
                self.assert_one_pulse_per_beat(rhythm)

    def test_off_beats(self):
        rhythm = self.load(12, {"10.5": [34], "2.25": [35], "1": [33]})
        self.assertEqual(
            [(position, sleeptime) for (position, _), sleeptime in rhythm.beats],
            [("1", 0), ("2", 1.0), ("2.25", 0.25), ("3", 0.75), ("4", 1.0), ("5", 1.0), ("6", 1.0), ("7", 1.0),
             ("8", 1.0), ("9", 1.0), ("10", 1.0), ("10.5", 0.5), ("11", 0.5), ("12", 1.0), ("13", 1.0)])
        self.assert_one_pulse_per_beat(rhythm)

    def test_beats_out_of_range(self):
        for length, beat in ((4, "0.5"), (4, "5.5"), (4, "7"), (4, "10"), (12, "14")):
            with self.subTest(length=length, beat=beat):
                with self.assertRaises(AssertionError):
                    self.load(length, {beat: [33]})

    def test_supplied_rhythms(self):
        files = glob.glob(os.path.join(TESTS_DIR, "!soundbanks", "r0 *", "*.json"))
        self.assertTrue(files)
        for file in files:
            with self.subTest(file=os.path.basename(file)):
                self.assert_one_pulse_per_beat(Rhythm(file))


if __name__ == '__main__':
    unittest.main()
