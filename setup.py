import os.path

from Cython.Build import cythonize
import numpy
from setuptools import Extension, setup

if os.path.isfile("./src/soundrack/audio_engine.pyx"):
    setup(ext_modules=cythonize("./src/soundrack/audio_engine.pyx"), include_dirs=[numpy.get_include()])
elif os.path.isfile("./src/soundrack/audio_engine.c"):
    setup(ext_modules = [Extension("soundrack.audio_engine", ["./src/soundrack/audio_engine.c"], include_dirs=[numpy.get_include()])])
