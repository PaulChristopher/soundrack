import logging
import os 
import sys
import time

from soundrack import SoundMachine, PercussionMachine

# TODO Change ID to fit your setup, see test_sound.py
VALID_SOUNDDEVICE_ID = 1 

logging.basicConfig(stream=sys.stdout, level=logging.DEBUG)
logger = logging.getLogger()
dir_path = os.path.dirname(os.path.realpath(__file__))
sm = SoundMachine(VALID_SOUNDDEVICE_ID)
pm = PercussionMachine(sm)
pm.load("r0", f"{dir_path}/!soundbanks")
rhythms = pm.get_available_rhythms()
print(f"Available rhythms: {pm.get_available_rhythms()}")

print("Test playing a rhythm")
rhythm=0
if rhythm in rhythms:
    print(f"Playing rhythm {rhythm}: {pm.get_rhythm_info(rhythm)['meta']}")
    playing_thread = pm.play(rhythm)
    time.sleep(10)
    print("Stopping...")
    pm.stop()
    print("Waiting until stopped")
    playing_thread.join()
    print("Rhythm stopped regularily after cycle end. Use pm.exit() to stop a rhythm immediately.")
else:
    print(f"Rhythm {rhythm} does not exist in the soundbank")
time.sleep(2)

print("Test playing a rhythm with velocity information")
print(f"Playing rhythm 1: {pm.get_rhythm_info(1)['meta']}")
playing_thread = pm.play(1)
time.sleep(10)
print("Stopping...")
pm.stop()
print("Waiting until stopped")
playing_thread.join()
print("Rhythm stopped regularily after at cycle end. Use pm.exit() to stop a rhythm immdediately.")
time.sleep(2)

print("Test playing a non existing rhythm")
r = 200
playing_thread = pm.play(r) # Check playing_thread or check for "if r in rhythms"
if not playing_thread:
    print(f"Sorry, rhythm {r} does not exist!")
else:
    print(f"Ups, {r} does exist! Stopping...")
    pm.stop()
time.sleep(2)

print("Test rhythm change and speed up")
playing_thread = pm.play(4)
time.sleep(10)
pm.change(5)
time.sleep(10)
for i in range(0,5):
    pm.speed_up()
    time.sleep(2)
pm.stop()
playing_thread.join()

print("Testing callback")
logger.setLevel(logging.ERROR)

def my_callback(event: dict):
    print(event)

pm.add_event_callback(my_callback)
playing_thread = pm.play(0)
time.sleep(10)
print("Stopping rhythm")
pm.stop()
playing_thread.join()
print("Playback stopped. Running heart beat...")
time.sleep(5)
print("Test finished! Exiting...")
