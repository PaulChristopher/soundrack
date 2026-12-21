""" Automated test: Mixer must not read outside of the sample data

Needs no sound device.
Run with "python -m unittest test_autom_mixer -v" inside the directory /tests

"""
import glob
import os
import struct
import tempfile
import types
import unittest

import numpy

from soundrack import audio_engine
from soundrack.sound_machine import Sound

TESTS_DIR = os.path.dirname(os.path.realpath(__file__))
BLOCKSIZE = 512
FADEOUTLENGTH = 30000
FADEOUT = numpy.ones(2*FADEOUTLENGTH, numpy.float32)
SPEED = numpy.power(2, numpy.arange(0.0, 84.0) / 12).astype(numpy.float32)


class MixerTest(unittest.TestCase):
    """The sample (value 1000) is embedded in a larger array filled with the value 30000.

    Reading outside of the sample is therefore noticed but does not crash the test.
    """
    FRAMES = 20000
    GUARD = 100000  # Number of frames before and after the sample

    def make_sound(self, nframes=FRAMES, loop=-1, tuning=0.0, bend_increment=0.0, pos=0, frames=FRAMES):
        memory = numpy.full(2*(self.GUARD + frames + self.GUARD), 30000, numpy.int16)
        data = memory[2*self.GUARD:2*(self.GUARD + frames)]
        data[:] = 1000
        return types.SimpleNamespace(
            sound=types.SimpleNamespace(data=data, midinote=60), note=60, pos=pos, loop=loop, nframes=nframes,
            tuning=tuning, bend_increment=bend_increment, localvolume=1.0, fadeoutpos=0, isfadeout=False)

    def play(self, snd, max_blocks=150):
        """Play until the end but not longer than max_blocks. Returns the number of blocks played"""
        for block in range(1, max_blocks + 1):
            finished = []
            out = audio_engine.mixaudiobuffers([snd], finished, BLOCKSIZE, FADEOUT, FADEOUTLENGTH, SPEED)
            self.assertLess(out.max(), 1001, msg=f"Read outside of the sample in block {block}, position {snd.pos}")
            if finished:
                return block
        return max_blocks

    def test_unlooped(self):
        self.assertEqual(self.play(self.make_sound()), 40)

    def test_looped(self):
        self.assertEqual(self.play(self.make_sound(loop=100)), 150)

    def test_length_too_long(self):
        self.assertEqual(self.play(self.make_sound(nframes=50000)), 40)

    def test_loop_end_on_last_frame(self):
        # nframes = loop end + 2, see Sound
        self.assertEqual(self.play(self.make_sound(loop=0, nframes=self.FRAMES + 1)), 150)

    def test_loop_end_out_of_range(self):
        self.assertEqual(self.play(self.make_sound(loop=100, nframes=50000)), 150)

    def test_loop_start_out_of_range(self):
        for loop in (self.FRAMES - 2, 50000):
            with self.subTest(loop=loop):
                self.assertEqual(self.play(self.make_sound(loop=loop, nframes=50000)), 40)

    def test_very_short_samples(self):
        for frames in range(1, 8):
            for loop in (-1, 0):
                with self.subTest(frames=frames, loop=loop):
                    self.play(self.make_sound(frames=frames, nframes=frames, loop=loop))

    def test_fadeout(self):
        snd = self.make_sound(loop=100, nframes=50000)
        snd.isfadeout = True
        self.assertLess(self.play(snd), 150)

    def test_slow_down_to_standstill_ends_sound(self):
        for loop in (-1, 100):
            with self.subTest(loop=loop):
                blocks = self.play(self.make_sound(bend_increment=-0.02, loop=loop))
                self.assertAlmostEqual(blocks, 50, delta=1)

    def test_no_backward_playback(self):
        snd = self.make_sound(tuning=-3.0, pos=1000)
        self.play(snd)
        self.assertEqual(snd.pos, 1000)
        snd.tuning = 0.0    # Continue
        self.play(snd, 1)
        self.assertEqual(snd.pos, 1000 + BLOCKSIZE)

    def test_standstill_near_the_end(self):
        self.play(self.make_sound(tuning=-1.0, pos=self.FRAMES - 2))

    def test_negative_position(self):
        self.play(self.make_sound(pos=-5000))


class SoundTest(unittest.TestCase):
    FRAMES = 2000

    def load(self, loop=None, frames_claimed=FRAMES, bytes_missing=0, channels=2):
        """Write and load a wav file

        frames_claimed: Number of frames according to the header
        bytes_missing: Number of bytes missing at the end of the file
        """
        data = numpy.full(self.FRAMES*channels, 1000, numpy.int16).tobytes()
        data = data[:len(data) - bytes_missing]
        size = frames_claimed*channels*2
        chunks = b'WAVE'
        if loop:
            chunks += b'smpl' + struct.pack('<L9i6i', 60, 0, 0, 0, 60, 0, 0, 0, 1, 0, 0, 0, loop[0], loop[1], 0, 0)
        chunks += b'fmt ' + struct.pack('<LHHLLHH', 16, 1, channels, 44100, 44100*channels*2, channels*2, 16)
        chunks += b'data' + struct.pack('<L', size)
        with tempfile.TemporaryDirectory() as directory:
            file = os.path.join(directory, "60.wav")
            with open(file, "wb") as f:
                f.write(b'RIFF' + struct.pack('<L', len(chunks) + size) + chunks + data)
            return Sound(None, file, 60, 127)

    def test_valid_file(self):
        for channels in (1, 2):
            with self.subTest(channels=channels):
                sound = self.load(channels=channels)
                self.assertEqual((sound.loop, sound.nframes, sound.nframes_total), (-1, self.FRAMES, self.FRAMES))
                self.assertEqual(len(sound.data), 2*self.FRAMES)

    def test_valid_loop(self):
        sound = self.load(loop=(100, 1500))
        self.assertEqual((sound.loop, sound.nframes, sound.nframes_total), (100, 1502, self.FRAMES))

    def test_truncated_file(self):
        for channels in (1, 2):
            with self.subTest(channels=channels):
                with self.assertLogs('soundrack', 'WARNING'):
                    sound = self.load(frames_claimed=5000, channels=channels)
                self.assertEqual((sound.nframes, sound.nframes_total), (self.FRAMES, self.FRAMES))

    def test_file_ends_within_a_frame(self):
        with self.assertLogs('soundrack', 'WARNING'):
            sound = self.load(bytes_missing=3)
        self.assertEqual((sound.nframes, len(sound.data)), (self.FRAMES - 1, 2*(self.FRAMES - 1)))

    def test_loop_end_out_of_range(self):
        for end in (self.FRAMES - 1, 5000):
            with self.subTest(end=end):
                sound = self.load(loop=(100, end))
                self.assertEqual((sound.loop, sound.nframes), (100, self.FRAMES))

    def test_invalid_loop_is_ignored(self):
        for loop in ((5000, 6000), (-5, 1000), (1000, 500)):
            with self.subTest(loop=loop):
                with self.assertLogs('soundrack', 'WARNING'):
                    sound = self.load(loop=loop)
                self.assertEqual((sound.loop, sound.nframes), (-1, self.FRAMES))

    def test_supplied_samples(self):
        files = glob.glob(os.path.join(TESTS_DIR, "!soundbanks", "*", "*.wav"))
        self.assertTrue(files)
        for file in files:
            with self.subTest(file=os.path.relpath(file, TESTS_DIR)):
                sound = Sound(None, file, 60, 127)
                self.assertLessEqual(sound.nframes, len(sound.data) // 2)
                self.assertLess(sound.loop, sound.nframes - 2)


if __name__ == '__main__':
    unittest.main()
