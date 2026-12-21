#
#   Based on https://github.com/josephernest/SamplerBox/blob/master/samplerbox.py
#
""" SoundMachine: A simple, sample-based and round-robin-capable synthesizer

Mix and play in-memory wave file samples in real-time using sounddevice.OutputStream

Depends on audio_engine.pyx for high-performance real-time audio processing and mixing (Cython module),
see audio_engine.pyx

In the main samples directory, soundbanks must be organized as separate directories:
0 MyInstrument1_Sounbank
1 MyInstrument2_Soundbank
r1 MyPercussion1_Soundbank
r2 MyPercussion2_Soundbank

The directory names needs to be prefixed with a soundbank ID (such as 0 or r1) followed 1) by one space 2)
and a name / description of the soundbank. Soundbanks are loaded by ID / prefix only.

Audio samples must be uncompressed wave files with a sample rate of 44100 Hz, stereo or mono, 16 or 24 bit.
Other files are not loaded.

The audio sample files need to be in the format {entry_no}-{velocity}-{sample-variant}.wav, e.g.
0.wav ... 127.wav: Simple numbers if velocity is not needed
0-80.wav, 0-127.wav, 1-80.wav, 1-127.wav ... : With velocity information
0-80-1.wav, 0-80-2.wav ... : with velocity and alternative samples for round robin playback
Files with any additional text in their name (e.g. "48 Kick.wav", "48_old.wav") are ignored.

As in the original version of SamplerBox by Joseph Ernest: The entry number is assumed to be the midinote number.
If a midinote is missing (48.wav, 50.wav, 51.wav, 55.wav), SoundMachine tries to compensate for the missing
files by chaning the playback speed (see parameter should_fill). Although there is no 49.wav file, there 
will be a callable entry 49, which is based on entry 48 and 48.wav with a higher playback speed.

Note: To find a working sounddevice output device for your machine, use /test/test_sound.py
Run "python test_sound.py -l" to list available devices
Test playback with "python test_sound.py -d ID_as_int test.wav"

Usage examples: See /tests 

"""
from __future__ import annotations
import logging
import math
import os
import random
import re
import threading
import weakref

import numpy
import psutil
import sounddevice

from . import audio_engine
from .wave_reader import WaveRead
 

logger = logging.getLogger(__name__)


class PlayingSound:
    def __init__(self, soundmachine:SoundMachine, sound:Sound, note:int, loop:bool=None, attenuation:float=1.0, tuning:float=0.0):
        self.soundmachine = soundmachine
        self.sound = sound
        self.pos = 0
        self.fadeoutpos = 0
        self.isfadeout = False
        self.note = note

        if loop is None:
            # Autodetec loop mode: If loop markers available, play looped
            if self.sound.loop != -1:  # 0 is a valid loop start
                loop = True
            else:
                loop = False

        self.loop = self.sound.loop
        self.nframes = self.sound.nframes
        self.nframes_total = self.sound.nframes_total
        if loop and self.loop == -1:  # a loop is request for a file without any loop markers
            self.loop = 0
        if not loop and self.loop != -1:  # a file containing loop markers is requested for an unlooped playback
            self.loop = -1
            self.nframes = self.nframes_total

        self.localvolume = attenuation
        self.tuning = tuning    # Changes playback speed, see audio_engine.pyx variable speed
        self.bend_increment = 0 # Linear change / ramp up of playback speed, see audio_engine.pyx variable speed

    def fadeout(self):
        logger.debug(f"Fading out {self.note}")
        self.isfadeout = True

    def stop(self):
        try:
            logger.debug(f"Stopping {self.note}")
            self.soundmachine._playingsounds.remove(self)
        except Exception:
            pass


class Sound:
    def __init__(self, soundmachine:SoundMachine, filename:str, midinote:int, velocity:int):
        self.soundmachine = soundmachine
        wf = WaveRead(filename)
        self.fname = filename
        self.midinote = midinote
        self.velocity = velocity
        self.tuning = 0.0
        samplerate, channels, bits = wf.getframerate(), wf.getnchannels(), 8 * wf.getsampwidth()
        if samplerate != 44100 or channels not in (1, 2) or bits not in (16, 24):
            wf.close()
            raise ValueError(f"Must be 44100 Hz, stereo or mono, 16 or 24 bit, not {samplerate} Hz, {channels} channel(s), {bits} bit")
        framesize = wf.getsampwidth() * wf.getnchannels()
        data = wf.readframes(wf.getnframes())
        data = data[:len(data) // framesize * framesize]  # A truncated file may end within a frame
        self.data = self.frames2array(data, wf.getsampwidth(), wf.getnchannels())
        # Rely on the data actually read: The header of a truncated file promises more frames
        self.nframes_total = len(data) // framesize
        if self.nframes_total < wf.getnframes():
            logger.warning(f"{filename} is truncated: {self.nframes_total} of {wf.getnframes()} frames available")
        self.loop = -1
        self.nframes = self.nframes_total
        if wf.getloops():
            loop_start, loop_end = wf.getloops()[0]
            nframes = min(loop_end + 2, self.nframes_total)
            if 0 <= loop_start < nframes - 2:
                self.loop = loop_start
                self.nframes = nframes
            else:
                logger.warning(f"{filename}: Ignoring invalid loop {loop_start}-{loop_end}")
        wf.close()

    def play(self, note:int, loop:bool=None, attenuation:float=1.0, tuning:float=0.0):
        snd = PlayingSound(self.soundmachine, self, note,
                           loop=loop,
                           attenuation=attenuation,
                           tuning=tuning if tuning else self.tuning)
        self.soundmachine._playingsounds.append(snd)
        logger.debug(f"Sample file played: {self.fname}")
        return weakref.proxy(snd)

    def frames2array(self, data, sampwidth, numchan):
        if sampwidth == 2:
            npdata = numpy.frombuffer(data, dtype=numpy.int16)
        elif sampwidth == 3:
            npdata = audio_engine.binary24_to_int16(data, len(data) // 3)
        if numchan == 1:
            npdata = numpy.repeat(npdata, 2)
        return npdata


class SoundMachine:
    """A class for loading soundbanks and playing samples

    Attributes [READ-ONLY]:
    -----------
    MAX_SAMPLES: int [=128]
       Max number of samples allowed
    MAX_POLYPHONY: int [=20]
        Max number of sounds allowed to play simultaneously
    volume: float [0.0 - 1.0]
        -12db applied overall attenuation by default
    preset: string
        ID of soundbank loaded
    basename: string
        Name of soundbank loaded
    dirname: string
        Full path soundbank loaded
        Name of last sample set loaded
    loading_error_msg: string
        When loading has failed: Displayabel error message for the user
    samples_meta: dict
        Meta information on loaded samples
    """

    def __init__(self, sounddevice_id:int, latency:str|float='low'):
        """Creates a new SoundMachine

        Parameters:
        -----------
        sounddevice_id: int
            A valid and working sounddevice ID, see tests/test_sound.py
        latency: string | float, optional
            See documentation sounddevice for more information on latency settings
            and undistorted playback: https://deepwiki.com/spatialaudio/python-sounddevice/4.3-real-time-audio-processing#latency-management

        Raises:
        -------
        sounddevice.PortAudioError | ValueError
            If the audio device does not exist or could not be opened
        """
        self.MAX_SAMPLES:int = 128   # Soundbank size: MAX_SAMPLES allowed
        self.MAX_POLYPHONY:int = 20  # Max number of sounds allowed playing in parallel
        self.volume:float = 10 ** (-12.0 / 20)  # -12dB default attenuation

        self.basename:str = None     # [READ-ONLY] Name of currently loaded sample set
        self.preset:str = "0"        # [READ-ONLY] Shortcut of currently loaded sample set such as 0 or r0
        self.dirname:str = None      # [READ-ONLY] Full path of currently loaded sample set
        self.samples_meta:list = [None]*self.MAX_SAMPLES # [READ_ONLY] Meta information soundbank entries such as
                                                    # number of velocity levels, number of round-robin samples
        
        self._samples:dict[tuple[int, int], list[Sound]] = {} # Dict holding the audio samples. key: tuple(note, vel), value: list of Sound objects
        self._playingsounds:list[PlayingSound] = [] # Sounds active, i.e. sounds currently processed and played
        self._last_played_variant:dict[tuple[int, int], int] = {} # Round-robin-mode only: Keep track of the last played variant of a sample so as to avoid repetitions

        self._samplesdir:str = '.'

        self._sounddevice_id:int = sounddevice_id
        self._sounddevice_latency:str|float = latency
        self._sounddevice:sounddevice.OutputStream = None

        self._loading_thread:threading.Thread = None
        self._signal_stop_loading:bool = False
        self._files_loaded:int = 0
        self._files_error:int = 0
        self.loading_error_msg:str = "" # [READ-ONLY] Error message if something went wrong during soundbank loading
        self._after_load:callable = None

        self._fadeoutlength = 30000
        self._fadeout = numpy.linspace(1., 0., self._fadeoutlength)  # by default, float64
        self._fadeout = numpy.power(self._fadeout, 6)
        self._fadeout = numpy.append(self._fadeout, numpy.zeros(self._fadeoutlength, numpy.float32)).astype(numpy.float32)
        self._speed = numpy.power(2, numpy.arange(0.0, self.MAX_SAMPLES) / 12).astype(numpy.float32)  # Playback speed per semitone, covers all notes

        self._start(sounddevice_id, latency)

    def __del__(self):
        self._stop()

    def _start(self, device, latency):
        try:
            self._sounddevice = sounddevice.OutputStream(device=device, blocksize=512, samplerate=44100, channels=2,
                                                         dtype='int16', latency=latency, callback=self._audiostream_callback)
            self._sounddevice.start()
            logger.info(f'Opened audio device #{device}')
        except Exception as e:
            logger.error(f'Error opening audio device #{device}: {e}')
            raise

    def _stop(self):
        if self._sounddevice:  # None if the audio device could not be opened
            self._sounddevice.stop()

    def load(self, preset:str, samplesdir:str, load_async:bool=False, after_load:callable=None, index_start:int=None, 
             index_end:int=None, should_fill:bool=True) -> threading.Thread|None:
        """Load a soundbank into memory

        All sounds currently playing are stopped. Use index_start and index_end to combine parts of several soundbanks.
        Errors do not raise an exception: Check loading_error_msg after loading, it is empty in case of success.

        Parameters:
        -----------
        preset: string
            Soundbank ID as indicated in the directory name "0" for "0 MyInstrument1", "r0" for "r0 Rhythm1"
        samplesdir: string
            Path to the main directory containing all our soundbanks
        load_async: bool, optional
            Set to True for "async" loading with Threading.thread, which allows for canceling an ongoing load
            without loading the whole soundbank.
        after_load: callable, optional
            Custom code called after loading has finished regularily. Check loading_error_msg or _files_error here.
        index_start: int, optional
        index_end: int, optional 
            Allows for partial loading of a soundbank. index_start=0 and index_end=5 loads the files 0.wav ... 4.wav.
        should_fill: bool, optional
            True: Fill in missing notes / wave-files by changing the playbackspeed of the lower note
        
        Returns:
        --------
        Threading.thread | None
            Returns None in case of blocking, synchronious loading
            Returns threading.Thread in case of "async" loading
        """
        self._after_load = after_load
        # Check if an active loading thread is currently running.
        # If so, tell the thread to stop, wait until stopped, then proceed.
        if self._loading_thread:
            self._signal_stop_loading = True  
            self._loading_thread.join()

        self._signal_stop_loading = False
        self._loading_thread = threading.Thread(target=self._load_samples,
                                                kwargs={'samplesdir': samplesdir,
                                                        'preset': preset,
                                                        'index_start': index_start,
                                                        'index_end': index_end,
                                                        'should_fill': should_fill})
        self._loading_thread.daemon = True
        self._loading_thread.start()

        if not load_async:
            self._loading_thread.join()  # Wait until thread has finished and all samples have been completely loaded
            return
        return self._loading_thread  # "Async" only: Return loading thread so as to be able to monitor loading progress

    def _clear_soundbank(self, index_start, index_end):
        for i in range(index_start, index_end):
            self.samples_meta[i] = {'velocity': 0, 'variants': 0, 'derived': False}
            for j in range(128):
                self._samples.pop((i, j), None)

    def _load_samples(self, samplesdir, preset, index_start=None, index_end=None, should_fill=True):
        index_start = index_start or 0
        index_end = index_end or self.MAX_SAMPLES

        # Get full directory name of requested soundbank with ID self.preset
        if not os.path.isdir(samplesdir):
            self.loading_error_msg = f'Samples directory does not exist: {samplesdir}'
            logger.error(self.loading_error_msg)
            return # Just return and do NOT touch the currently loaded soundbank
        basename = None
        for item in os.listdir(samplesdir):
            if item.startswith("%s " % preset) and os.path.isdir(os.path.join(samplesdir, item)):
                basename = item
                break
        if basename:
            self._samplesdir = samplesdir
            self.preset = preset
            self.basename = basename
            self.dirname = os.path.join(samplesdir, basename)
        else:
            self.loading_error_msg = f'Requested soundbank does not exist: {preset}'
            logger.error(self.loading_error_msg)
            return # Just return and do NOT touch the currently loaded soundbank

        # Stop all sounds and clear soundbank entries
        logger.info(f'Loading soundbank {self.basename}')
        self._playingsounds.clear()
        self._clear_soundbank(index_start, index_end)
        
        # Scan directory and try to load the audio samples
        self._files_loaded = 0
        self._files_error = 0
        self.loading_error_msg = ""
        file_pattern = r"(?P<note>\d{1,3})(?:-(?P<velocity>\d{1,3}))?(?:-(?P<sample>\d{1,2}))?"
        for file in os.listdir(self.dirname):
            if self._signal_stop_loading:
                return
            fname, ftype = os.path.splitext(file)
            if ftype.lower() != ".wav":
                continue
            match = re.fullmatch(file_pattern, fname)
            if not match:
                logger.warning(f"Ignoring {file}: File name does not match note-velocity-variant.wav")
            else:
                sample_info = {key: int(value) if value else None for key, value in match.groupdict().items()}
                if sample_info["note"] > 127 or (sample_info["velocity"] or 0) > 127:
                    logger.error(f"Ignoring {file}: Note or velocity not in range 0-127")
                    self._files_error += 1
                    continue
                # Partial loading: Skip files outside of the requested range
                if not index_start <= sample_info["note"] < index_end:
                    continue
                # Check available memory
                fpath = os.path.join(self.dirname, file)
                fsize = os.path.getsize(fpath)
                memory_available = psutil.virtual_memory().available
                if fsize >= (memory_available - 1024*1024): # +1MB for saftey
                    self.loading_error_msg = f"Cannot load sample: Not enough memory" 
                    logger.error(self.loading_error_msg)
                    self._files_error += 1
                    continue
                # Load sample, actual file loading is done by Sound.__init__ WaveRead.
                midinote = sample_info["note"]
                velocity = 127 if sample_info["velocity"] is None else sample_info["velocity"]
                try:
                    if (midinote, velocity) in self._samples:
                        self._samples[midinote, velocity].append(Sound(self, fpath, midinote, velocity))
                        self.samples_meta[midinote]['variants'] += 1
                    else:
                        self._samples[midinote, velocity] = [Sound(self, fpath, midinote, velocity)]
                        self.samples_meta[midinote]['velocity'] += 1
                        self.samples_meta[midinote]['variants'] = 1
                except Exception as e:
                    logger.error(f"Error loading file {fpath}, midinote:{midinote}, velocity{velocity}")
                    logger.exception(e)
                    self._files_error += 1
                else:
                    logger.debug(f"Loaded file {fpath}")
                    self._files_loaded += 1

        # Each midinote/sample can have 128 velocity varieties 0..127.
        # Construct a complete map of notes and try to fill the gaps (missing notes, missing velocity levels)
        initial_keys = set(self._samples.keys())
        for midinote in range(self.MAX_SAMPLES):
            lastvelocity = None
            # First pass: Build complete velocity dict for a note and fill in missing velocity levels
            for velocity in range(128):
                if (midinote, velocity) not in initial_keys:
                    # Next higher velocity level is missing: take the last availalbe lower one
                    self._samples[(midinote, velocity)] = lastvelocity
                else:
                    if not lastvelocity:
                        # Zero problem: Velocity 0 was missing, 5 was found, fill up until 5 with velocity level of 5
                        for v in range(velocity):
                            self._samples[(midinote, v)] = self._samples[(midinote, velocity)]
                    lastvelocity = self._samples[(midinote, velocity)]
            # Second pass: Fill in missing notes
            if not lastvelocity and should_fill:
                # No lastvelocity? Happens only, if a note is completely missing. Fill up with the last lower note
                # and adjust the playback speed, see audio_engine.pyx, SPEED[snd.note - snd.sound.midinote]
                for velocity in range(128):
                    if (midinote-1, velocity) in self._samples: 
                        self._samples[(midinote, velocity)] = self._samples[(midinote-1, velocity)]
                        self.samples_meta[midinote] = self.samples_meta[midinote-1].copy()  # Do not mark the original note as derived, too
                        if self._samples[(midinote-1, velocity)] is not None:
                            self.samples_meta[midinote]['derived'] = True

        if self._files_loaded and not self._files_error:
            logger.info(f'Soundbank successfully loaded: {self.basename}, {self._files_loaded} files')
        elif not self.loading_error_msg:
            self.loading_error_msg = f'Soundbank {self.basename}: {self._files_loaded} files loaded, {self._files_error} files with errors'
            logger.error(self.loading_error_msg)
        self._loading_thread = None
        if self._after_load:
            self._after_load()

    def _audiostream_callback(self, outdata, frame_count, time_info, status):
        rmlist = []
        del self._playingsounds[:-self.MAX_POLYPHONY]  # In place: Other threads may add or remove sounds at the same time
        b = audio_engine.mixaudiobuffers(self._playingsounds, rmlist, frame_count, self._fadeout, self._fadeoutlength,
                                         self._speed)
        for e in rmlist:
            try:
                self._playingsounds.remove(e)
                logger.debug(f"Removing {e}")
            except Exception:
                pass
        b *= self.volume
        numpy.clip(b, -32768, 32767, out=b)  # Limit loud mixes, otherwise int16 overflows
        outdata[:] = b.reshape(outdata.shape)

    def set_volume(self, volume:float):
        """Set volume

        Parameters:
        -----------
        volume: float
            Attenuation in the the range 0.0 - 1.0
        """
        _volume = sorted([0.0, volume, 1.0])[1]
        self.volume = _volume

    def play(self, entry:int, velocity:int=127, loop:bool=None, attenuation:float=1.0, tuning:float=0.0) -> PlayingSound|None:
        """Play a specific entry / midi note in the soundbank

        Parameters:
        -----------
        entry: int 
            entry number / midi note number to play
        velocity: int, optional
            velocity
        loop: bool
            Play looped or unlooped; None = autodetect
        attenuation: float
            Apply extra local attenuation besides self.volume
        tuning: float
            Local tuning / playback speed change

        Returns:
        ========
        PlayingSound | None
            Returns a weakref for a PlayingSound instance or None in case of an error.
            Control playback with PlayingSound.fadeout() or PlayingSound.stop().
            Change PlayingSound.tuning to change the playback speed during playback.
            Use PlayingSound.bend_increment for a linear speed ramp up (or down, if negative) during playback.
            A sound which is slowed down to a standstill by a negative bend_increment has ended.
            Change volume during playback by adjusting PlayingSounds.localvolume.
        """
        sound = None
        samples = self._samples.get((entry, velocity))  # None: Does not exist or soundbank is currently being loaded
        if not samples:
            logger.debug(f"Requested soundbank entry {entry} with velocity {velocity} does not exist")
            return sound
        try:
            samples_available = len(samples)
            sample_to_play = 0
            if samples_available == 2:
                if (entry, velocity) in self._last_played_variant:
                    # Alternate 
                    sample_to_play = int(not self._last_played_variant[(entry, velocity)])
                else:
                    # In case of first play: Start with variant 0
                    sample_to_play = 0
                self._last_played_variant[(entry, velocity)] = sample_to_play
            elif samples_available > 2:
                if (entry, velocity) in self._last_played_variant:
                    # Choose randomly but do not repeat last variant
                    # (which may not exist anymore if a different soundbank has been loaded)
                    last_played = self._last_played_variant[(entry, velocity)]
                    sample_to_play = random.choice([i for i in range(samples_available) if i != last_played])
                else:
                    # In case of  first play: Start with variant 0
                    sample_to_play = 0
                self._last_played_variant[(entry, velocity)] = sample_to_play
            sound = samples[sample_to_play].play(entry, loop=loop, attenuation=attenuation, tuning=tuning)
        except Exception as e:
            logger.error("Error playing sound")
            logger.exception(e)
        else:
            logger.debug(f"Playing {entry}, velocity {velocity}, attenuation {attenuation}, loop={loop}")
        return sound

    def is_playing(self) -> bool:
        """Indicates whether the soundmachine is active and playing

        Returns:
        --------
        bool
            True if playing, False if not
        """
        return bool(len(self._playingsounds))

    def has_velocity(self, midinote:int) -> bool|None:
        """Returns information, if a midinote has several wave-files for velocity specific playback

        Parameters:
        -----------
        midinote: int
            Entry / midinote to check

        Returns:
        --------
        bool | None
            True if yes, False if not. None in case of error.
        """
        if 0 <= midinote < self.MAX_SAMPLES:
            if self.samples_meta[midinote]['velocity'] > 1:
                return True
            return False
        return None

    def has_variants(self, midinote:int) -> bool|None:
        """Returns information, if a midinote has several variants / round-robin samples
        
        Parameters:
        -----------
        midinote: int
            Entry / midinote to check

        Returns:
        --------
        bool | None
            True if yes, False if not. None in case of error.
        """
        if 0 <= midinote < self.MAX_SAMPLES:
            if self.samples_meta[midinote]['variants'] > 1:
                return True
            return False
        return None

    def concave(self, x:float) -> float:
        """SF2 Concave Curve: Logarithmic attenuation curve mapped to [0.0, 1.0].

        Formula: -20 / 96 * log10((1 - x)^2)

        Parameters:
        -----------
        x: float [0.0 - 1.0]

        Returns:
        --------
        float
            Calculated y value
        """
        if x <= 0.0:
            return 0.0
        if x >= 1.0:
            return 1.0
        inv = 1.0 - x
        squared = inv * inv
        result = (-20.0 / 96.0) * math.log10(squared)
        return sorted([0.0, result, 1.0])[1]

    def convex(self, x:float) -> float:
        """SF2 Convex Curve: Mirror of the concave curve across both axes.

        Formula: 1.0 - Concave(1.0 - x)

        Parameters:
        -----------
        x: float [0.0 - 1.0]

        Returns:
        --------
        float
            Calculated y value
        """
        if x <= 0.0:
            return 0.0
        if x >= 1.0:
            return 1.0
        return 1.0 - self.concave(1.0 - x)

    def vel2att_concave(self, velocity:int) -> float:
        """Convert a given midi velocity into an attenuation factor using a concave function

        Parmeters:
        ----------
        velocity: int [0-127]

        Returns:
        --------
        float [0.0 - 1.0]
            attenuation factor
        """
        velocity = sorted([0, velocity, 127])[1]
        return self.concave(velocity/127.0)

    def vel2att_convex(self, velocity:int) -> float:
        """Convert a given midi velocity into an attenuation factor using a convex function

        Parmeters:
        ----------
        velocity: int [0-127]

        Returns:
        --------
        float [0.0 - 1.0]
            attenuation factor
        """
        velocity = sorted([0, velocity, 127])[1]
        return self.convex(velocity/127.0)

    def vel2att_linear(self, velocity:int) -> float:
        """Convert a given midi velocity into an attenuation factor using a linear function

        Parmeters:
        ----------
        velocity: int [0-127]

        Returns:
        --------
        float [0.0 - 1.0]
            attenuation factor
        """
        velocity = sorted([0, velocity, 127])[1]
        return velocity/127.0
