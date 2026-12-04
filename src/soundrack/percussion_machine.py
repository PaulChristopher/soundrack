"""PercussionMachine: A simple, percussion-oriented sequenzer

Load predefined rhythms in JSON format and play them using SoundMachine. Adjust playback speed
freely within the range of PercussionMachine BPM_AVAILABLE without changing the pitch. 

Note: Sound samples are always played until the end and not looped. The sequenzer is meant 
to be used for short, percussive sounds only. In the rhythm definition file therefore, only
the start time of the playback of a sample could be specified and not the stop time. 

The rhythm definition files need to be consecutivley numbered (1.json. 2.json...) and saved
within a SoundMachine soundbank directory.

JSON format rhythm definition file:
{
    "meta": {
        "name": "Elementary Kirtan rhythm mridanga only",
        "description": "8 beat pattern",
        "length" : 8
    },
    "beats": {
        "1": [30,33],
        "2": [],
        "3": [34],
        "4": [26,34],
        "5": [30,33],
        "6": [23],
        "7": [23,34],
        "8": [34]
    }
}

It is important to specify the cycle length in section meta['lenght], i.e. how many
full beats the rhythm is comprised of.  

Note on section "beats": The dictionary key is the beat number and indicates the time when
a sound should be played. "1.5" means, that an off-beat is played between beat 1 and
beat 2. All in all, the key can be any numeric float value between two main beats. 

The dictionary values contain a list of soundbank entries / sample numbers which should
be played at a specific time [int]. Velocity information could be provided using a list
[entry, velocity], e.g. "7": [ [23,80],34]. By default, velocity to attenuation is converted
in a linear way. Use [20,80,"convex"] for a conversion based on a convex function,
[20,80,"concave"] for a conversion based on an concave function.

Usage examples: See /tests/test_percussion_machine.py

"""
from collections import OrderedDict
import json
import logging
import os
import queue
import threading
import time

import numpy

from . import precision_timer, sound_machine


logger = logging.getLogger(__name__)


class Rhythm:
    def __init__(self, file):
        with open(file) as f:
            self.rhythm = json.load(f)
        self.file = file
        self.meta = self.rhythm['meta']
        self.beats = self.rhythm['beats']
        # Check format
        assert 'length' in self.meta, f"No cycle length given"
        assert isinstance(self.meta['length'], int) and self.meta['length'] >= 2, f"Wrong length given: Must be integer value <=2"
        for beat in range(1, self.meta['length'] + 2):  # +1:range starts with 1; +2:add an empty end marker!
            _beat = str(beat)
            if _beat not in self.beats:
                self.beats[_beat] = []
        self.beats = OrderedDict(sorted(self.beats.items()))
        keys = list(self.beats.keys())
        assert keys[0]==str(1) and keys[-1]==str(self.meta['length']+1), f"Keys/beats out of range 1..length"
        # Add pulse markers (=-1) to all main beats such as 1, 2... Pulse markers fire a
        # pulse event during playback e.g. to blink an LED, see PercussionMachine._player.
        # Hearbeat pulse is only running if there is no playback. Important: No pulse event for
        # the end marker length+1, which is alredy beat 1.
        for beat in self.beats:
            if float(beat).is_integer() and beat != self.meta['length']+1:
                self.beats[beat].append(-1)
        # Calculate the sleep times between the playbacks assuming 60bpm. The sleep time then gets
        # "stretched" / "shrunken" by the desired playback speed, see PercussionMachine._player.
        self.timing = list(self.beats.keys())
        self.timing = list(map(float, self.timing))
        self.timing = numpy.diff(self.timing).tolist()
        self.timing.insert(0, 0)
        self.beats = list(zip(self.beats.items(), self.timing))


class PercussionMachine:
    """A class for playing rhythm patterns defined in JSON-files using SoundMachine
    
    Attributes [READ-ONLY]:
    -----------
    volume: float
        Global attenuation 0..1, change with set_volume
    bmp: int
        Current playback speed in beat per minute, change with speed_up, speed_down, set_speed
    rhythm: int
        Rhythm number actively played.-1 for no playback.
    rhythm_new: int
        During playback and requested rhythm change: the new rhythm to play after the cycle
        has finished
    """
    def __init__(self, soundmachine:sound_machine.SoundMachine, speed:int=16, volume:float=1.0, 
                 calib_player:float=0.999, calib_heartbeat:float=0.995):
        """Create a new PercussionMachine

        Parameters:
        -----------
        soundmachine: SoundMachine
            SoundMachine instance to use with PercussionMachine
        speed: int, optional
            Initial playback speed in ticks (not BMP!)
        volume: float, optional
            Attenuation 0.0. - 1.0
        calib_player: float, optional
            Calibration for _player
        calib_hearbeat: float, optional
            Calibration for _heartbeat
        """

        self.MAX_RHYTHMS = 50  # So far: 50 JSON files with rhythm definitions

        self.BPM_AVAILABLE = [
            40, 42, 44, 46, 48, 50, 52, 54, 56, 58,
            60, 63, 66, 69,
            72, 76, 80, 84, 88, 92, 96, 100, 104, 108, 112, 116, 120,
            126, 132, 138,
            144, 152, 160, 168, 176, 184, 192, 200, 208,
            216, 224, 232, 240
        ]

        self.volume = volume    # attenuation 0..1
        self.bpm = None         # [READ-ONLY] current playback speed in beats per minute (bpm)
        self._speed = None      # virtual switch position of the metronom in ticks, see BPM_AVAILABLE[ticks]
        self._stretch = None    # factor by which the default timing of a rhythm is strechted/compressed depending on the requested playback speed
        
        self._soundmachine = soundmachine
        self._after_load = None
        self._rhythms = {}

        self.rhythm = -1                   # [READ-ONLY] current rhythm played 0...x, -1=no rhythm played
        self.rhythm_new = None             # [READ-ONLY]
        self.rhythm_stop_requested = None  # [READ-ONLY]

        self._playing_thread = None
        self._exit = None   # Exit flag _playing_thread, see _player

        self._calibration_player = calib_player
        self._calibration_heartbeat = calib_heartbeat
        logger.info("Calibrate the precision of PercussionMachine with "
                    "PercussionMachine.__init(calib_player=.., calib_heartbeat=..)")

        self._callbacks = []    # List of registered event callbacks, see add_event_callback

        # Set speed and init self.bmp, self._speed, self. _stretch as requested
        self.set_speed(speed)   

        # Start heartbeat: Runs only if there is no playback.
        self._heartbeat_thread = None
        self._should_beat = True
        self._start_heart_beat()

    def load(self, preset:str, rhythmsdir:str, index_start:int=None, index_end:int=None, 
             load_async:bool=False, after_load:callable=None):
        """Load a rhythm soundbank (samples and rhythm definition files) from rhythmsdir

        Parameters:
        -----------
        preset: string
            Rhythm set number id such as "r0"
        rhythmsdir: string
            Path to the main directory containing our different soundbanks
        index_start: int, optional
            Start index soundbank, 0 loads 0.wav into soundbank index 0
        index_end: int, optional
            Stop index soundbank
        load_async: bool, optional
            Set to True for asynchronious loading
        after_load: callable, optional
            Custom code called after a complete, successfull load

        Returns:
        --------
        None
            In case of load_async=False
        Threading.thread
            In case of load_async=True: Loading thread
        """
        self._after_load = after_load
        return self._soundmachine.load(preset, rhythmsdir, load_async=load_async, 
                                       after_load=self._post_load, index_start=index_start, index_end=index_end)

    def _post_load(self):
        loaded_rhythms_dir = self._soundmachine.dirname
        for rhythm in range(self.MAX_RHYTHMS):
            file = os.path.join(loaded_rhythms_dir, "%d.json" % rhythm)
            if os.path.isfile(file):
                try:
                    self._rhythms[rhythm] = Rhythm(file)
                except Exception as e:
                    logger.error(f"Error loading and parsing {file}")
                    logger.exception(e)
        if self._after_load:
            self._after_load()

    def set_volume(self, volume:float):
        """Set volume

        Parameters:
        -----------
        volume: float
            Attenuation in the the range 0.0-1.0
        """
        _volume = sorted([0.0, volume, 1.0])[1]
        self.volume = _volume

    def set_speed(self, ticks:int):
        """Set playback speed using the built-in metronome and its given scale

        Parameters:
        -----------
            ticks: int [0 - len(self.BPM_AVAILABLE)-1]
                Control dial's position of our virtual metronom in ticks
        """
        self._speed = sorted([0, ticks, len(self.BPM_AVAILABLE)-1])[1]
        self.bpm = self.BPM_AVAILABLE[self._speed]
        self._stretch = 60.0 / self.BPM_AVAILABLE[self._speed]
        logger.info(f"Setting speed to {self._speed} ticks [{self.bpm}bpm]")

    def set_speed_ext(self, seconds:float):
        """Set playback speed based on a time interval in seconds

        Parameters:
        -----------
            seconds: float
                Time interval in seconds between two beats
        """
        self.bpm = 60.0 / seconds
        self.bpm = sorted([self.BPM_AVAILABLE[0], self.bpm, self.BPM_AVAILABLE[-1]])[1]
        self._stretch = 60.0 / self.bpm
        self._speed = self.bpm2ticks(self.bpm)
        logger.info(f"Setting speed to {self.bpm}bpm")

    def bpm2ticks(self, bpm: int|float):
        """For a reqeusted playback speed in bpm, get the ticks

        Parameters:
        -----------
            bpm: int|float
                Beats per minute to convert in ticks

        Returns:
        --------
            int
                Ticks. If bpm is not in BPM_AVAILABLE, the method returns an approximation,
                e.g.bpm=122 returns the ticks for 120 bpm.
        """
        try:
            return self.BPM_AVAILABLE.index(bpm)
        except ValueError:
            approximated_bpm = self.BPM_AVAILABLE[0]
            for available_bpm in self.BPM_AVAILABLE:
                if available_bpm > bpm:
                    break
                approximated_bpm = available_bpm
            return self.BPM_AVAILABLE.index(approximated_bpm)

    def speed_up(self):
        """Increase playback speed by one tick
        """
        self._speed += 1
        self.set_speed(self._speed)

    def speed_down(self):
        """Decrease playback speed by one tick
        """
        self._speed -= 1
        self.set_speed(self._speed)

    def _start_heart_beat(self):
        if not self._heartbeat_thread:
            self._heartbeat_thread = threading.Thread(target=self._heart_beat, daemon=True)
            self._should_beat = True
            self._heartbeat_thread.start()
            logger.debug("Started heart beat")

    def _stop_heart_beat(self):
        self._should_beat = False
        self._heartbeat_thread = None
        logger.debug("Stopped heart beat")

    def _heart_beat(self):
        bpm_old = self.bpm
        start = []
        end = []
        calibration = 1
        while self._should_beat:
            # Counteract drifting by a run-time comparison and calculating a correction factor
            start.append(time.perf_counter())
            time_to_wait = 60.0/self.bpm
            if len(start) and len(end):
                time_waiting_took = end[0]-start[0]
                if self.bpm == bpm_old:
                    # Same speed: Try to compensate diviations
                    calibration = (time_to_wait/time_waiting_took)*self._calibration_heartbeat
                    start.pop(0)
                    end.pop(0)
                else:
                    # Speed has changed: Reset measurements
                    calibration = 1*self._calibration_heartbeat
                    bpm_old = self.bpm
                    start.clear()
                    end.clear()
            # When in heart beat mode, i.e. percussion machine is not playing: send pulse event only
            self._send_event({'type': 'pulse'})
            precision_timer.sleep(time_to_wait*calibration)
            end.append(time.perf_counter())

    def _player(self):
        self._send_event({'type': 'start', 'rhythm': self.rhythm})
        self._stop_heart_beat()
        bpm_old = self.bpm
        length_old = self._rhythms[self.rhythm].meta['length']
        start = []
        end = []
        calibration = 1
        while self.rhythm >= 0:  # Set to -1 to stop normally after a cycle
            # Counteract drifting by a run-time comparison and calculating a correction factor
            start.append(time.perf_counter())
            should_take = (60.0/bpm_old)*self._rhythms[self.rhythm].meta['length']
            if len(start) and len(end):
                took = end[0]-start[0]
                if self.bpm == bpm_old and self._rhythms[self.rhythm].meta['length'] == length_old:
                    # Same speed: Try to compensate diviations
                    calibration = (should_take/took)*self._calibration_player
                    start.pop(0)
                    end.pop(0)
                else:
                    # Speed has changed / time signature has changed: Reset measurements
                    calibration = 1*self._calibration_heartbeat
                    bpm_old = self.bpm
                    length_old = self._rhythms[self.rhythm].meta['length']
                    start.clear()
                    end.clear()

            # Rhythm change after cycle?
            if self.rhythm_new is not None:
                self._send_event({'type': 'change_occured', 'rhythm': self.rhythm, 'rhythm_new': self.rhythm_new})
                self.rhythm = self.rhythm_new
                self.rhythm_new = None

            # Play a rhythm cycle, set self._exit for an early exit inside a cycle.
            for (position, instrument_beats), sleeptime in self._rhythms[self.rhythm].beats:
                if sleeptime:
                    precision_timer.sleep(sleeptime*self._stretch*calibration)
                for instrument_beat in instrument_beats:
                    try:
                        if isinstance(instrument_beat, int):
                            # instrument_beat has no velocity information
                            if instrument_beat < 0:
                                self._send_event({'type': 'pulse'})
                            else:
                                self._soundmachine.play(instrument_beat, attenuation=self.volume, loop=False)
                        elif isinstance(instrument_beat, list) and 2 <= len(instrument_beat) <=3:
                            # instrument_beat has velocity information
                            entry = int(instrument_beat[0])
                            velocity = int(instrument_beat[1])
                            velocity = sorted([0, velocity, 127])[1]
                            if self._soundmachine.has_velocity(entry):
                                # Velocity levels are provided as files: Leave volume unchanged
                                self._soundmachine.play(entry, velocity=velocity, attenuation=self.volume, loop=False)
                            else:
                                # Change the volume to imitate softer, less louder hits
                                attenuation = self._soundmachine.vel2att_linear(velocity)
                                if len(instrument_beat) == 3:
                                    if instrument_beat[2] == "concave":
                                        attenuation = self._soundmachine.vel2att_concave(velocity) 
                                    if instrument_beat[2] == "convex":
                                        attenuation = self._soundmachine.vel2att_convex(velocity)                               
                                self._soundmachine.play(entry, velocity=velocity, attenuation=attenuation * self.volume, loop=False)
                    except Exception as e:
                        logger.error(f"Error playing {instrument_beat}")
                        logger.exception(e)
                if self._exit:  # Fast stop
                    break
            # Rhythm cycle ended
            end.append(time.perf_counter())

        if self._exit:
            self._send_event(
                {'type': 'exit', 'rhythm': self.rhythm_stop_requested, 'rhythm_new': self.rhythm_new})
        else:
            self._send_event(
                {'type': 'stop_occured', 'rhythm': self.rhythm_stop_requested})

        self._playing_thread = self._exit = self.rhythm_new = self.rhythm_stop_requested = None
        self._start_heart_beat()

    def play(self, rhythm:int) -> threading.Thread|None:
        """Play a rhythm

        Parameters:
        -----------
        rhythm: int
            Index/number of the rhythm to play

        Returns:
        --------
        threading.Thread | None
            playingthread which can be monitored with playingthread.join()
            None in case of failure, e.g. if rhythm does not exist or already playing
        """
        if rhythm not in self._rhythms:
            logger.error(f"Rhythm {rhythm} does not exist")
            return None
        if not self._playing_thread:
            self.rhythm = rhythm
            self._playing_thread = threading.Thread(target=self._player, daemon=True)
            self._playing_thread.start()
            logger.info(f"Playing rhythm {self.rhythm}")
            return self._playing_thread
        else:
            logger.info(f"Play: Already playing. Ignoring second call to play {rhythm}. Use change, stop, or exit.")
            return None

    def is_playing(self) -> bool:
        """Check if the percussion machine is currently active and playing

        Returns:
        --------
        bool
            True if the percussion machine is actively playing a rhythm, otherwise False.
        """
        return True if self._playing_thread else False

    def stop(self) -> threading.Thread|None:
        """Stop a rhythm after the cycle has finished

        Returns:
        --------
        threading.Thread | None
            playingthread which can be monitored with playingthread.join()

        """
        if self._playing_thread:
            logger.info(
                f"Stopping rhythm {self.rhythm} after cycle has finished")
            self._send_event({'type': 'stop_requested', 'rhythm': self.rhythm})
            self.rhythm_stop_requested = self.rhythm
            self.rhythm = -1
            return self._playing_thread
        else:
            logger.info(f"Not playing, nothing top stop")
            return None

    def exit(self):
        """Stop a rhythm as soon as possible before the cycle has finished
        """
        if self._playing_thread:
            logger.info(f"Stopping rhythm {self.rhythm} as soons as possible")
            self.rhythm_stop_requested = self.rhythm
            self._exit = True
            self.rhythm = -1

    def change(self, rhythm:int) -> bool:
        """Change to a different rhythm and keep playing

        Parameters:
        -----------
        rhythm: int
            Index/number of the new rhythm

        Returns:
        --------
        bool
            True in case of successfull scheduling
            False in case of failure, e.g. if new rhythm does not exist
        """
        if rhythm not in self._rhythms:
            logger.error(f"Rhythm {rhythm} does not exist")
            return False

        if self._playing_thread:
            if rhythm != self.rhythm_new:
                self._send_event({'type': 'change_requested',
                                 'rhythm': self.rhythm, 'rhythm_new': rhythm})
                self.rhythm_new = sorted(
                    [0, rhythm, len(self._rhythms) - 1])[1]
                logger.info(f"Changing to rhythm {self.rhythm_new}")
            else:
                logger.info(
                    f"Change: Rhythm change to {self.rhythm_new} already scheduled. Ignoring second call.")
            return True
        else:
            logger.info("Nothing to change, not playing.")
            return False

    def cancel(self):
        """Cancel a scheduled rhythm change / rhythm stop
        """
        if self._playing_thread and self.rhythm_new:
            self._send_event(
                {'type': 'change_canceled', 'rhythm': self.rhythm, 'rhythm_new': self.rhythm_new})
            self.rhythm_new = None
            logger.info("Canceling rhythm change")
        elif self._playing_thread and self.rhythm == -1:
            self.rhythm = self.rhythm_stop_requested
            self.rhythm_stop_requested = None
            self._send_event({'type': 'stop_canceled', 'rhythm': self.rhythm})
        else:
            logger.info(
                "Nothing to cancel, not playing or no rhythm change scheduled")

    def get_available_rhythms(self) -> list:
        """Get a list of valid rhythm numbers

        Returns:
        --------
        list
            List of rhythms loaded in the percussion machine

        """
        return list(self._rhythms.keys())

    def get_rhythm_info(self, rhythm:int) -> dict:
        """Return metadata / information for the requested rhythm

        Returns:
        --------
        dict | None
            Dictionary with information such as file, name, length, description
            None in case of error
        """
        if rhythm not in self._rhythms:
            logger.error(f"Rhythm {rhythm} does not exist")
            return None
        return {
            'file': self._rhythms[rhythm].file,
            'meta': self._rhythms[rhythm].meta
        }

    def add_event_callback(self, callback: callable) -> bool:
        """Add a callback so as to receive events / notifications

        Parameters:
        -----------
        callback: callable
            Function callback(event) which is called on a certain event
            Supported events:
                start  (playback begin)
                stop_requested (regular stop after cycle has finished)
                stop_occured (fired after rhythm has been stopped)
                stop_canceled (fired after a stop has benn canceled)
                exit   (immediate stop)
                change_requested (fired at request for a rhythm change)
                change_occurred (fired after rhythm has changed)
                change_canceled (fired after change has been canceled)
                pulse  (heart-beat pulse depending on bpm)

        Returns:
        --------
        bool
            True if callback has been successfully added, false if not. Note: One and the same 
            callback function can only registered once.

        """
        class EventCallbackWrapper:
            def __init__(self, event_callback, event_queue):
                self.callback = event_callback
                self.queue = event_queue
                self.should_run = True

            def __call__(self, *args, **kwargs):
                while self.should_run:
                    event = self.queue.get()
                    self.callback(event)

            def __eq__(self, other):
                return self.callback == other

        # Do not allow multiple registrations of the same callback function
        if callback not in self._callbacks:
            # Simple decoupling by using a queue and a listening thread, see _send_event.
            event_queue = queue.Queue()
            callback = EventCallbackWrapper(callback, event_queue)
            thread = threading.Thread(target=callback, daemon=True)
            thread.start()
            self._callbacks.append(callback)
            return True
        else:
            logger.info(f"Callback {callback} already registered. Ignoring...")
            return False

    def _send_event(self, event):
        for callback in self._callbacks:
            # So as to be fast and as non-blocking as possible: Put the event in the
            # queue quickly and let the listening thread on the other side do the heavy
            # work of performing the actual callback.
            callback.queue.put(event)

    def remove_event_callback(self, callback:callable) -> bool:
        """Remove a registered callback

        Parameters:
        -----------
        callback: callable
            Callback to remove

        Returns:
        --------
        bool
            True in case of success, else False
        """
        if callback in self._callbacks:
            self._callbacks.remove(callback)
            return True
        return False
