"""
A precise sleep function based on win_precise_time (Win), libc.so.6(Unix.like) or libc.dylib(macOS)

Available functions: 
def usleep(us:int) : Sleep us microseconds (µs)
def sleep(s:float) : Sleep s seconds (s)

"""
import ctypes
import logging
import platform

WIN = True if platform.win32_ver()[0] else False
MAC = True if platform.mac_ver()[0] else False
UNIX = True if platform.libc_ver()[0] else False

logger = logging.getLogger(__name__)

usleep = None
if WIN:
    try:
        import win_precise_time as wpt
        def usleep(us:int): wpt.sleep(us/1_000_000)
    except ImportError:
        logger.error("Could not import sleep form package win_precise_time")
    else:
        logger.info("Successfully imported win_precise_time")
elif UNIX:
    try:
        usleep = ctypes.CDLL('libc.so.6')
        usleep = usleep.usleep
    except FileNotFoundError:
        logger.error("Could not load usleep from libc.so.6")
    else:
        logger.info("Successfully imported libc.so.6")
elif MAC:
    try:
        usleep = ctypes.CDLL('libc.dylib')
        usleep = usleep.usleep
    except FileNotFoundError:
        logger.error("Could not load usleep from libc.dylib")
    else:
        logger.info("Successfully imported libc.dylib")
else:
    logger.error("Unsupported platform: Not running on Windows, macOS or Unix-like system")


sleep = None
if not usleep:
    import time
    sleep = time.sleep
    logger.warning("Using Python's default time.sleep, which may cause imprecisions")
else:
    def sleep(seconds:float): usleep(seconds*1_000_000)
