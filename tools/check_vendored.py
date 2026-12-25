"""Check that every file in gsd/ is still the file that was copied from Graph Scale Dynamics."""
import hashlib
import json
from pathlib import Path

GSD = Path(__file__).resolve().parents[1] / "gsd"
note = json.loads((GSD / "VENDORED.json").read_text(encoding="utf-8"))
wrong = [name for name, digest in note["files"].items() if not (GSD / name).is_file() or hashlib.sha256((GSD / name).read_bytes()).hexdigest() != digest]
print(f"GSD build {note['build']}, commit {note['commit']}: " + (f"{len(note['files'])} files, all as they were copied" if not wrong else "changed or missing: " + ", ".join(wrong)))
raise SystemExit(bool(wrong))
