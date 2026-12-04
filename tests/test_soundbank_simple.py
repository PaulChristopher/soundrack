import logging
import os 
import sys
import time

from soundmachine import SoundMachine

# TODO Change ID to fit your setup, see test_sound.py
VALID_SOUNDDEVICE_ID = 1 

logging.basicConfig(stream=sys.stdout, level=logging.DEBUG)
logger = logging.getLogger()
dir_path = os.path.dirname(os.path.realpath(__file__))
sm = SoundMachine(VALID_SOUNDDEVICE_ID)
sm.load("1", f"{dir_path}/!soundbanks", should_fill=True)

# Play two tones
print("Playing tones...")
time.sleep(1)
tone1 = sm.play(48)
time.sleep(1)
tone2 = sm.play(49) # No 49.wav file! Toggle should_fill to see the effect
time.sleep(1)
if tone2: tone2.fadeout()
time.sleep(1)
tone1.fadeout()
time.sleep(1)
del tone1, tone2

# Play a non existing tone
print("Trying to play a empty entry in the soundbank...")
tone = sm.play(0)
if tone:
    time.sleep(1)
    tone.stop()
else:
    print("Sorry, entry 0 does not exist in the soundbank")

# Loop test
print("Playing a file with loop-markers unlooped")
tone = sm.play(48, loop=False)
try: 
    while tone:
        time.sleep(0.5)
except ReferenceError:
    print("Finished playing")

print("Playing a file without loop-markers looped")
tone = sm.play(59, loop=True)
time.sleep(3) 
tone.stop()

# Test tuning
print("Test tuning of a sample")
for tuning in [0.1, 0.2, 0.3]:
    tone = sm.play(60, tuning=tuning)
    time.sleep(1)

# Test acceleration / bending
print("Test acceleration during playback")
tone = sm.play(60)
tone.bend_increment = 0.02
time.sleep(0.5)
tone.fadeout()
time.sleep(1)

print("Tests finished")
