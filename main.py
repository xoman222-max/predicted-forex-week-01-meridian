"""Sandbox entrypoint for predicted-forex-week-01.

Runs offline with env_secrets=false: copies PREDICTED.json (the
bind-by-receipt file at the repo root) to /output/PREDICTED.json.
The live bot (bot.py) runs on the entrant's own machine.
"""

import shutil
from pathlib import Path


def main():
    src = Path(__file__).resolve().parent / "PREDICTED.json"
    dst_dir = Path("/output")
    try:
        dst_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        dst_dir = Path("output")
        dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst_dir / "PREDICTED.json")
    print(f"copied {src} -> {dst_dir / 'PREDICTED.json'}")


if __name__ == "__main__":
    main()
