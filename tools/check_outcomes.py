"""Do the page and GSD's law card call and colour an outcome alike?  uv run python tools/check_outcomes.py
The colours are read from both files. Where this machine has node, every kind of name a run can end with, or look like on its way, is put through the page's own reading too."""
import re
import shutil
import subprocess
from pathlib import Path

from pretend import ends

from lab import leaning

WEB = Path(__file__).resolve().parents[1] / "web"
CLASSES = {1: "torus", 2: "Klein bottle", 3: "sphere", 4: "projective plane", 5: "other", 6: "space", 7: "apart", 8: "none"}
NAMES = {  # lab/runner.py name_of_the_end, lab/cubes.py, lab/leaning.py
    "open": ("above the floor", "still going", leaning.OPEN, ""), "torus": ("torus", "torn torus"), "Klein bottle": ("Klein bottle", "torn Klein bottle"), "sphere": ("sphere",), "projective plane": ("projective plane",),
    "other": ("\u03c7 = \u221216, one-sided", "\u03c7 = \u221216, two-sided", "one-sided surface", "torn two-sided surface"),
    "apart": ("2 tori", "3 Klein bottles", "Klein bottle + torus", "2\u00d7 Klein bottle + torus", "2 \u03c7 = \u22128, one-sided", "8 cubes", "cubes", "2 torn tori", "torn torus + torus", "2 spheres", "2 one-sided surfaces"),
    "none": ("floor, no closed sheet", "settled, no closed sheet", "floor, sheet not read", "pinched sheet", "closed ladders", "ladders", "ladders and cubes", "floor, no 3D space"),
    "space": ("3-torus", "a twisted flat 3D space", "2 flat 3D spaces"),
    "tube": ("sheet or tube", "2 sheets or tubes"), "one-sided": ("one-sided tangle",), "two-sided": ("two-sided tangle",)}
wrong = 0


def check(said: str, fine: bool) -> None:
    global wrong
    wrong += not fine
    print(f"{'ok   ' if fine else 'WRONG'} {said}")


card, style = (WEB / "card" / "law_badge.js").read_text(encoding="utf-8"), (WEB / "style.css").read_text(encoding="utf-8")
block = card[card.index("const ENDS = {"):card.index("const ENOUGH")]
colours = {(a or b): c for a, b, c in re.findall(r"(?:'([^']+)'|(\w+)): \['(#[0-9a-f]{6})'", block)}
check(f"the card has these outcomes: {', '.join(colours)}", list(colours) == list(CLASSES.values()))
for place, name in CLASSES.items():
    found = re.findall(rf"--s{place}:(#[0-9a-f]{{6}})", style)
    check(f"{name}: {colours[name]} on the card, {' and '.join(found)} on the page", found == [colours[name]])

node = shutil.which("node")
if node:
    script = f"globalThis.document = {{}}; {(WEB / 'shapes.js').read_text(encoding='utf-8')}\nfor (const name of {[one for all_ in NAMES.values() for one in all_]!r}) console.log(classOf(name));"
    told = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout.split("\n")
    wanted = [kind for kind, all_ in NAMES.items() for _one in all_]
    off = [(name, got, kind) for name, got, kind in zip([one for all_ in NAMES.values() for one in all_], told, wanted, strict=False) if got != kind]
    check(f"{len(wanted)} names each fall in their class {off or ''}", not off)
else:
    print("      no node here: the names were not put through the page")
ends("An outcome has one class and one colour, on the card and on the page.", wrong)
