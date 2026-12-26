"""Start the lab:  uv run python run.py   (or: python3 run.py, with numpy and scipy installed)"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> None:
    parser = argparse.ArgumentParser(description="GSDv2, the GSD dial lab: grow, watch and compare the shapes of known laws on GSD's own engines")
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--host", default="127.0.0.1", help="the address to listen on (0.0.0.0 for the local network)")
    parser.add_argument("--allow-host", action="append", default=[], metavar="NAME", help="another name the lab is reached by, as in the browser's address bar: your site's, where a proxy passes it on")
    parser.add_argument("--base-path", default="", metavar="/PATH", help="the path the page stands under, if the proxy passes that on too; one that takes it away needs nothing here")
    parser.add_argument("--workers", type=int, help="how many runs at once (default: one a core; can be changed on the page)")
    parser.add_argument("--data", type=Path, help="where runs are kept (default: data/)")
    parser.add_argument("--go", action="store_true", help="go on at once with runs left from an earlier session, without a press on the page")
    parser.add_argument("--no-browser", action="store_true", help="do not open the page in your browser")
    given = parser.parse_args()
    if sys.version_info < (3, 12):
        raise SystemExit("the lab needs Python 3.12 or newer, as GSD does")
    try:
        import numpy  # noqa: F401
        import scipy  # noqa: F401
    except ImportError:
        raise SystemExit("numpy and scipy are missing: start with  uv run python run.py") from None
    from lab import DATA, server
    server.serve(given.port, given.host, given.allow_host, given.workers, given.data or DATA, given.go, not given.no_browser, given.base_path)


if __name__ == "__main__":
    main()
