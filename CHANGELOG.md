# Changelog

## 0.10.0
This version fixes many bugs in timing, loading and mixing. Some of the fixes require changes in your code or soundbanks,
please read the next section before updating.

### Breaking changes
- **Events renamed:** `change_occured` is now `change_occurred` and `stop_occured` is now `stop_occurred`. Callbacks which check
for the old names do not react anymore, there is no error message.
- **Calibration removed:** `PercussionMachine` does not accept `calib_player` and `calib_heartbeat` anymore and raises a `TypeError`.
Just remove these parameters, the timing does not need any calibration.
- **Invalid sound device:** `SoundMachine` raises `sounddevice.PortAudioError` or `ValueError` if the sound device cannot be opened.
Before, the error was only logged and there was no sound.
- **File names of samples:** Wav files with additional text in their name, such as `48 Kick.wav` or `48_old.wav`, are ignored.
Rename them to e.g. `48.wav`.
- **Format of samples:** Wav files which are not 44100 Hz, mono or stereo, 16 or 24 bit are not loaded. Before, files with a different
sample rate were played at the wrong pitch. Convert them to 44100 Hz.
- **Loading stops playback:** `SoundMachine.load()` stops all playing sounds, `PercussionMachine.load()` stops a playing rhythm.
- **Fewer dependencies:** `cython`, `setuptools`, `soundfile` and `win-precise-time` are not installed together with soundrack anymore.
If your own program uses one of them, add it to your own dependencies.

### Fixed: PercussionMachine
- Heartbeat and player do not drift anymore and keep a steady beat, also after a change of speed or rhythm length.
- Heartbeat and playback do not stop with an error at the first beat on Linux and macOS anymore.
- Rhythms with 9 or more beats can be loaded.
- No double `pulse` event at the end of a rhythm cycle.
- No additional heartbeats, and thus too many `pulse` events, after a short playback.
- `change()` selects the correct rhythm if the files are numbered from `1.json` or if there are gaps in the numbering.
- `cancel()` can cancel a change to rhythm 0.
- Rhythms of the previous soundbank are not available anymore after loading a different one.
- No error if `stop()` directly follows `play()`.

### Fixed: SoundMachine
- No crash when playing truncated wav files, files with invalid loop markers or sounds with a negative `bend_increment`.
- No crackling caused by an integer overflow if many loud sounds are played at the same time.
- Very high notes derived from a much lower sample can be played.
- `loop=False` works for samples with a loop starting at 0.
- `play()` returns `None` instead of raising a `KeyError` if a note is not available or a soundbank is being loaded.
- Notes do not stay silent after loading a soundbank with fewer round-robin variants.
- `index_start` and `index_end` of `load()` only load the requested notes, so that several soundbanks can be combined.
- Samples with velocity 0 are not treated like velocity 127 anymore.
- `loading_error_msg` contains a meaningful message for all loading errors.
- `samples_meta` does not mark original notes as `derived` anymore.

### Documentation
- Packages needed to build and run soundrack on Linux
- Mono samples, which have always been supported
- `tests/README.md`: Overview of listening tests and automated tests
