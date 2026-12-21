# Tests

This directory contains two categories of tests.

## 1. Listening tests and coding examples: `test_*.py`
Scripts to be started one by one. They play sounds or print measurements, and you judge the result yourself.
They also serve as examples of how to use soundrack in your own code.

Most of them need a sound device: List your devices with `python test_sound.py -l` and set `VALID_SOUNDDEVICE_ID`
in the script accordingly. Some scripts wait for keyboard input.

`test_sound.py` needs the package `soundfile`. `uv` installs it automatically for development. If you have installed soundrack
with pip, run `pip install soundfile` first.

| Script | Purpose |
| --- | --- |
| `test_sound.py` | List the available sound devices and play a wav file |
| `test_soundbank_simple.py` | Play, loop, fade out, tune and bend samples |
| `test_soundbank_velocity.py` | Samples with several velocity levels |
| `test_soundbank_velocity_roundrobin.py` | Velocity levels combined with round robin |
| `test_percussion_machine.py` | Play, change and stop rhythms, change the speed, receive events |
| `test_metronome.py` | Compare heartbeat and playback with a hardware metronome |
| `test_latency.py` | Check the delay between a key press and the sound |
| `test_precision_timer.py` | Measure the precision of the sleep function (no sound device needed) |

Example, run inside the directory `/tests`:

```
uv run python test_percussion_machine.py
```

## 2. Automated tests: `test_autom_*.py`
Real unit tests which check their results themselves and report "OK" or "FAILED". They need no sound device, no keyboard input
and take only a moment.

Run all automated tests in the root directory of the project, without starting any listening test:

```
uv run python -m unittest discover -s tests -p "test_autom_*.py" -v
```

**Important:** Do not omit `-p "test_autom_*.py"`. Otherwise unittest also imports, and thereby starts, the listening tests.

New automated tests need the prefix `test_autom_` to be found by this command.
