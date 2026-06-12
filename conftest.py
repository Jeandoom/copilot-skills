# Ensure project root is on sys.path so `from scripts import install` works
# even when rtk or other hooks change the working directory before pytest runs.
from pathlib import Path

import sys

_root = Path(__file__).resolve().parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))
