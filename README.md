# Dupefinder9001
duplicate finder

This is my first major project in python using PYQT5 for a GUI. I am hoping to make it both a GUI and CLI application.

Install PyQt5, then run `python DupeFindermultiprocess.py` for the GUI or use the command line:

```
python DupeFindermultiprocess.py INPUT_FOLDER OUTPUT_FOLDER CORES
```

Choose two different existing folders. The program moves duplicate files into the
output folder. An invalid core count falls back to one worker.

The scan stops before moving files if a read fails or a destination name already
exists. If a move fails, check both folders before retrying. Earlier moves are
not rolled back. The CLI returns 1 for a folder or file error and 2 for missing
or extra arguments.

Run `python -m unittest -v` to test with temporary folders.
