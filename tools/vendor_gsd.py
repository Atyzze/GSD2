"""Copy into gsd/ the part of a Graph Scale Dynamics checkout that the lab runs, byte for byte, and note what came from where.

    python3 tools/vendor_gsd.py ~/path/to/GSD

The part is found, not listed: every GSD module that the lab's own code reaches by import, the C and assembly those modules
build, the engine folders, and the calibration tables the probes read. Nothing in it is changed.
"""
import ast
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ENGINES = ("engine_c", "engine_base_asm", "engine_vector", "engine_rs", "engine_watch")
WITH = ("BUILD_NUMBER", "LICENSE", "graph_scale_dynamics/resources/__init__.py")


def modules(root: Path) -> set[Path]:
    def files(name: str):
        at = root / name.replace(".", "/")
        yield from (p for p in (at.with_suffix(".py"), at / "__init__.py") if p.is_file())

    def names(path: Path, base: Path):
        package = path.relative_to(base).parts[:-1]
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                yield from (a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                up = list(package[:len(package) - node.level + 1]) if node.level else []
                module = ".".join(up + ([node.module] if node.module else []))
                yield module
                yield from (f"{module}.{a.name}" for a in node.names)

    found: set[Path] = set()
    todo = [(p, HERE) for p in (HERE / "lab").glob("*.py")]
    while todo:
        path, base = todo.pop()
        for name in names(path, base):
            parts = name.split(".")
            for size in range(1, len(parts) + 1):
                for file in files(".".join(parts[:size])):
                    if file not in found:
                        found.add(file)
                        todo.append((file, root))
    return found


def main(root: Path) -> None:
    root = root.expanduser().resolve()
    if not (root / "graph_scale_dynamics").is_dir():
        raise SystemExit(f"{root} is not a Graph Scale Dynamics checkout")
    wanted = modules(root) | {root / name for name in WITH}
    wanted |= set((root / "graph_scale_dynamics/research").glob("*.c"))
    wanted |= set((root / "graph_scale_dynamics/resources/calibration").glob("*.json"))
    for folder in ENGINES:
        wanted |= {p for p in (root / folder).rglob("*") if p.is_file() and "target" not in p.relative_to(root).parts and p.suffix in (".c", ".h", ".S", ".rs", ".toml", ".lock")}
    out = HERE / "gsd"
    if out.is_symlink():
        out.unlink()
    elif out.exists():
        shutil.rmtree(out)
    held = {}
    for path in sorted(wanted):
        name = path.relative_to(root)
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, out / name)
        held[str(name)] = hashlib.sha256((out / name).read_bytes()).hexdigest()
    git = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True)
    changed = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--", *held], capture_output=True, text=True)
    note = {"source": "https://github.com/Atyzze/GSD", "commit": git.stdout.strip() if git.returncode == 0 else None,
            "uncommitted_changes_in_these_files": changed.stdout.split("\n")[:-1] if changed.returncode == 0 else None,
            "build": int((root / "BUILD_NUMBER").read_text().strip()), "files": held}
    (out / "VENDORED.json").write_text(json.dumps(note, indent=1) + "\n", encoding="utf-8")
    print(f"{len(held)} files, {sum((out / n).stat().st_size for n in held):,} bytes, GSD build {note['build']}, commit {(note['commit'] or 'unknown')[:12]}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
