"""
Precise sleep functions for Windows, Linux and macOS

Based on time.sleep: Since Python 3.11 it uses a high-resolution timer on Windows, too. The detour
via platform dependent C libraries is not necessary anymore.

Available functions: 
def usleep(us:int) : Sleep us microseconds (µs)
def sleep(s:float) : Sleep s seconds (s)

"""
import time


def sleep(seconds:float):
    time.sleep(seconds)


def usleep(us:int):
    time.sleep(us/1_000_000)
