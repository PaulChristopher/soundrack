# Building audio_engine.pyx during development
- Directly: Call ```python setup.py build_ext --inplace``` to transform the pyx-file into a c-file and platform dependent executable (.pyd, .so).
- Indirectly: Run a file which uses our package (see /tests) with ```uv run test_soundbank_simple.yp ```. This will trigger a rebuild, too.

# Building a sdist
In the package's root directory containg pyproject.toml and setup.py, run ```uv build --sdist```

# Building a wheel
Setup.py in sdist needs to be modified first. Since there is no pyx-file included in the sdist by uv but the c file only, setup.py needs to be changed as follows:

```python
from setuptools import Extension, setup
import numpy

setup(
    ext_modules = [Extension("soundrack.audio_engine", ["./src/soundrack/audio_engine.c"], include_dirs=[numpy.get_include()])]
)
```
Then run ```uv build --wheel```.

Building a wheel from a given sdist: uv build --wheel ./soundmachine-x.x.x.tar.gz

# Unified setup.py for "uv build" and "uv run"
The following setup.py seems to make it unnecessary to change setup.py in sdist_.tar.gz. The file works with ```uv run``` and ```uv build``` (without flags which builds the sdist and the wheel in the same run).
```python
import os.path

from Cython.Build import cythonize
import numpy
from setuptools import Extension, setup

if os.path.isfile("./src/soundrack/audio_engine.pyx"):
    setup(ext_modules=cythonize("./src/soundrack/audio_engine.pyx"), include_dirs=[numpy.get_include()])
elif os.path.isfile("./src/soundrack/audio_engine.c"):
    setup(ext_modules = [Extension("soundrack.audio_engine", ["./src/soundrack/audio_engine.c"], include_dirs=[numpy.get_include()])])
```

