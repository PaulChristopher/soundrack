import time
import logging
import sys


logging.basicConfig(stream=sys.stdout, level=logging.DEBUG)

logger = logging.getLogger()

print("Testing precision")
import soundrack.precision_timer as precision_timer
test_times = [0.1, 0.02, 0.01, 0.002]
for test_time in test_times:
    print(f"Waiting for {test_time} seconds")
    # Test 10 samples per entry
    for i in range(10):
        start = time.perf_counter()
        precision_timer.sleep(test_time)
        end = time.perf_counter()
        duration = end - start
        print(duration)
        float_precision = str(test_time)[::-1].find('.')
        if float_precision >= 0:
            duration_rounded = round(duration, float_precision)
            duration_truncated = int(duration * 10**float_precision) / 10**float_precision
            try:
                assert test_time == duration_truncated
            except AssertionError as e:
                print(f"====================> Ups!! Desired duration is {test_time}, got {duration_truncated}")
