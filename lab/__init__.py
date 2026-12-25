"""GSD dial lab: one known law at a time, many seeds. It runs, films and compares them on the engines and probes of Graph Scale Dynamics."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GSD = ROOT / "gsd"
DATA = ROOT / "data"
if str(GSD) not in sys.path:
    sys.path.insert(0, str(GSD))
BUILD = int((ROOT / "BUILD_NUMBER").read_text().strip())
NAME = f"GSDv2b{BUILD}"  # on the page, in the terminal and in the name of every file it hands out
