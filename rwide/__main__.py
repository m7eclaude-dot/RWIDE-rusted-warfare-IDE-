import argparse
import sys
import webbrowser
from pathlib import Path

from rwide import validator
from rwide.server import create_server


def main(argv=None):
    parser = argparse.ArgumentParser(prog="rwide", description="IDE for Rusted Warfare mods")
    parser.add_argument("--workspace", default=str(Path.home() / "RWIDE" / "mods"), help="folder holding your mods")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--check", metavar="MOD_FOLDER", help="check a mod for mistakes and exit")
    args = parser.parse_args(argv)
    if args.check:
        if not Path(args.check).is_dir():
            parser.error("--check needs a mod folder")
        report = validator.check_mod(args.check)
        for name, found in report.items():
            for p in found:
                print(f"{name}:{p['line']}: {p['level']}: {p['message']}")
        print(f"{sum(map(len, report.values()))} problem(s)")
        return int(any(p["level"] == "error" for found in report.values() for p in found))
    app, server = create_server(args.workspace, args.port)
    url = f"http://127.0.0.1:{server.server_address[1]}/#{app.token}"
    print(f"RWIDE is running. Open {url}\nMods folder: {app.workspace}\nClose this window to quit.", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
