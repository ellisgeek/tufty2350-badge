"""Import the badge app's modules the way the badge does: from the app's folder."""

import sys
from pathlib import Path

# keep __pycache__ out of the app folder, which deploys to the badge
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "system" / "apps" / "badge"))
