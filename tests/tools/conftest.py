"""This folder's test helpers (memory_tree) import as top-level modules; the
tools themselves are the installed `tools` package."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
