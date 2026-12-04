import logging
import os 
import sys
import time

from soundrack import SoundMachine

# TODO Change ID to fit your machine, see test_sound.py
VALID_SOUNDDEVICE_ID = 1 

logging.basicConfig(stream=sys.stdout, level=logging.DEBUG)
logger = logging.getLogger()
dir_path = os.path.dirname(os.path.realpath(__file__))
sm = SoundMachine(VALID_SOUNDDEVICE_ID)
sm.load("3", f"{dir_path}/!soundbanks")

print("Testing midinote 48")
for velocity in [20, 60, 80, 90, 127]:
    for i in range (7):
        tone = sm.play(48, velocity)
        time.sleep(0.18)
        tone.fadeout()

print("Testing midinote 49")
for velocity in [20, 60, 80, 90, 127]:
    for i in range (7):
        tone = sm.play(49, velocity)
        time.sleep(0.18)
        tone.fadeout()
