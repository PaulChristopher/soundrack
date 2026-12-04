import logging
import os 
import sys

from soundrack import SoundMachine, PercussionMachine

# TODO Change ID to fit your setup, see test_sound.py
VALID_SOUNDDEVICE_ID = 1 

logging.basicConfig(stream=sys.stdout, level=logging.ERROR)
logger = logging.getLogger()
dir_path = os.path.dirname(os.path.realpath(__file__))
sm = SoundMachine(VALID_SOUNDDEVICE_ID)
pm = PercussionMachine(sm, calib_player=0.999, calib_heartbeat=0.995)
pm.load("r0", f"{dir_path}/!soundbanks")

print("Testing heart beat stability: Compare output with a quality hardware metronom. Adjust calib_heartbeat if necessary.")
print(f"Speed is: {pm.bpm}bpm")

counter = 0
def my_callback(event: dict):
    global counter
    if event['type'] == "pulse":
        print(counter)
        counter += 1
        sm.play(33, attenuation=pm.volume)

pm.add_event_callback(my_callback)
input("Hit ENTER to continue to next test")


print("Testing playback stability: Compare output with a quality hardware metronom. Adjust calib_player if necessary.")
r=7
print(f"Playing rhythm {r}: {pm.get_rhythm_info(r)['meta']}")
print(f"Speed is: {pm.bpm}bpm")
pm.play(r)
input("Hit ENTER to exit")
pm.exit()
print("Test finished")
