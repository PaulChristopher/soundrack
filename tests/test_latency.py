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
sm.load("1", samplesdir=f"{dir_path}/!soundbanks")

while True:
    input('Press "Enter" to play a sound, ctrl c to stop.')
    tone = sm.play(58)
    time.sleep(1)
    tone.stop()
