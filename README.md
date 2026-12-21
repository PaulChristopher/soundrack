# Soundrack
A sample-based, round-robin capable synthesizer and percussion-oriented sequenzer written in Python and Cython, based on the [SamplerBox](https://samplerbox.org) [audio engine](https://github.com/josephernest/samplerbox).

Mix and play in-memory, wave-file-based audio samples in real-time with SoundMachine.

Load predefined rhythms in JSON format and play them using PercussionMachine. Adjust playback speed freely without changing the pitch.

## Installation
Install from PyPI:```pip install soundrack```

Not for every platform, a built wheel is provided. If there is no wheel available for your platform, the so called source distribution
(sdist) is downloaded. Python's build backend then tries to compile the included C code for your platform. Therefore a C++/C compiler needs
to be installed on your system: 
- Windows: https://wiki.python.org/python/platforms/WindowsCompilers.html
- Mac: Run ```xcode-select --install``` to install a C compiler. Test with ```gcc --version```.
- Linux (Debian/Ubuntu): Run ```sudo apt install build-essential python3-dev libportaudio2``` to install a C compiler, the Python headers and
the PortAudio library, which is needed for playback.

## SoundMachine
Audio samples must be uncompressed .wav-files with a sample rate of 44100 Hz, stereo or mono, 16 or 24 bit. Other files are not loaded.

Use https://www.polyphone.io to extract wave files from sf2-files. Use Polyphone to create loop points for your own samples by
importing a wave file into Polyphone and using the "Toolbox -> Auto loop" feature. Export wave file again with "Toolbox -> Wav export".

The wave files need to be named in the format ```{entry_number/midinote_number}-{velocity}-{sample-variant}.wav```, e.g.
- 0.wav ... 127.wav: Simple numbers if velocity information is not needed.
- 0-80.wav, 0-127.wav, 1-80.wav, 1-127.wav ... : With velocity information for levels 80 and 127.
- 0-80-1.wav, 0-80-2.wav ... : With velocity information and alternative samples for round-robin playback so as to
avoid the machine-gun effect when playing one and the same percussion sample again and again. Round-robin
randomley chooses between the available samples and never plays one and the same sample twice. The makes the playback sound more realistic.

Any additional text is not allowed: Files such as "48 Kick.wav" or "48_old.wav" are ignored and a warning is logged.

Wave files must be grouped as soundbanks in separate directories:
- 0 MyInstrument1_sounbank_directory
- 1 MyInstrument2_soundbank_directory
- r1 MyPercussion1_soundbank_directory
- r2 MyPercussion2_Soundbank_directory

The directory names needs to be prefixed with a soundbank ID (such as 0 or r1) followed 1) by one space 2)
and a name / description of the soundbank. Soundbanks are loaded by ID / prefix only.

```python
import os 
import sys
import time

from soundrack import SoundMachine

# TODO Change ID to fit your setup, see /tests/test_sound.py
VALID_SOUNDDEVICE_ID = 1 

# Load soundbank 1 from directory !soundbanks
path = os.path.dirname(os.path.realpath(__file__))
sm = SoundMachine(VALID_SOUNDDEVICE_ID)
sm.load("1", f"{path}/!soundbanks")

# Play midi note / entry 48
tone1 = sm.play(48)
time.sleep(5)
tone1.fadeout()

# Show help
print("Dive into 'help' to learn more about SoundMachine:")
help(SoundMachine)

```
There is no support for ADSR envelopes. And it is not planned. During playback, pitch and volume, however, can be changed by altering the PlayingSound properties PlayingSound.tuning, PlayingSound.localvolume and PlayingSound.bend_increment, see /tests/test_soundbank_simple.py

## PercussionMachine
Sound samples are always played until the end as one-shot samples and never looped. The sequenzer is meant 
to be used for short, percussive sounds only. In the rhythm definition file therefore, only
the start time of the playback can be specified and not the stop time. 

The rhythm definition files need to be consecutivley numbered (1.json. 2.json...) and saved
within a SoundMachine soundbank directory.

JSON format is:
```json
{
    "meta": {
        "name": "Test tune",
        "description": "Playing a 4/4 rhythm with soundbank entries 33 and 34",
        "length": 4
},
    "beats": {
        "1": [33],
        "2": [],
        "3": [34],
        "4": [34]
    }
}

```

To play a rhythm, just load the file by its number:

```python
import os 
import sys
import time

from soundrack import SoundMachine, PercussionMachine

# TODO Change ID to fit your setup, see tests/test_sound.py
VALID_SOUNDDEVICE_ID = 1 

# Load rhythm soundbank r0 from directory !soundbanks
dir_path = os.path.dirname(os.path.realpath(__file__))
sm = SoundMachine(VALID_SOUNDDEVICE_ID)
pm = PercussionMachine(sm)
pm.load("r0", rhythmsdir=f"{dir_path}/!soundbanks")
print(f"Available rhythms: {pm.get_available_rhythms()}")

print("Test playing a rhythm")
r=0
print(f"Playing rhythm {r}: {pm.get_rhythm_info(r)['meta']}")
playing_thread = pm.play(r)
if playing_thread:
    time.sleep(10)
    print("Stopping...")
    pm.stop()
    print("Waiting until stopped")
    playing_thread.join()
    print("Rhythm stopped regularily after cycle end. Use pm.exit() to stop a rhythm immediately.")

#Show help
print("Dive into 'help' to learn more about PercussionMachine:")
help(PercussionMachine)
```

There is a built-in correction mechanism to avoid metronome time drift: Each beat is scheduled for a fixed point in time,
so delays do not add up. Use /tests/test_metronome.py to compare the timing with a hardware metronome.

## Tests and Examples
See [/tests](https://github.com/PaulChristopher/soundrack/tree/master/tests)

# Credits
Work based on [SamplerBox](https://github.com/josephernest/samplerbox) by Joseph Ernest

# License
https://creativecommons.org/licenses/by-sa/3.0/
