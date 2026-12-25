"""Check that every file in gsd/ and web/card/ is still the file that was copied from Graph Scale Dynamics."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
bad = False
for folder, name in ((HERE / "gsd", "VENDORED.json"), (HERE / "web/card", "FROM_GSD.json")):
    note = json.loads((folder / name).read_text(encoding="utf-8"))
    wrong = [file for file, digest in note["files"].items() if not (folder / file).is_file() or hashlib.sha256((folder / file).read_bytes()).hexdigest() != digest]
    print(f"{folder.relative_to(HERE)}, GSD {f'build {note["build"]}, ' if 'build' in note else ''}commit {note['commit']}: " + (f"{len(note['files'])} files, all as they were copied" if not wrong else "changed or missing: " + ", ".join(wrong)))
    bad = bad or bool(wrong)
raise SystemExit(bad)
