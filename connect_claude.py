"""Adds Meeting Glass to the Claude Desktop settings file. Keeps everything else in it.

    python connect_claude.py           connect
    python connect_claude.py --remove  disconnect
"""

import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

NAME = "meeting-glass"
FILE = "claude_desktop_config.json"


def folders() -> list[Path]:
    """Claude Desktop has two possible settings folders on Windows, depending on the installer."""
    found = []
    if local := os.getenv("LOCALAPPDATA"):
        found += Path(local).glob("Packages/Claude_*/LocalCache/Roaming/Claude")
    if roaming := os.getenv("APPDATA"):
        found.append(Path(roaming) / "Claude")
    return [p for p in found if p.is_dir()]


def update(folder: Path, remove: bool) -> str:
    path = folder / FILE
    data = {}
    if path.exists() and path.read_text(encoding="utf-8-sig").strip():
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
            raise ValueError("unexpected content")
        shutil.copy2(path, path.with_name(f"{FILE}.{datetime.now():%Y%m%d-%H%M%S}.bak"))
    servers = data.setdefault("mcpServers", {})
    if remove:
        servers.pop(NAME, None)
    else:
        script = Path(__file__).resolve().with_name("mcp_server.py")
        servers[NAME] = {"command": sys.executable, "args": [str(script)]}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return str(path)


def main() -> int:
    remove = "--remove" in sys.argv
    places = folders()
    if not places:
        print("Claude Desktop was not found. Install it, open it once, then run this again.")
        return 1
    bad = 0
    for folder in places:
        try:
            print(("Removed from " if remove else "Connected in ") + update(folder, remove))
        except (ValueError, OSError) as e:
            bad += 1
            print(f"Not changed: {folder / FILE} ({e})")
    print("\nNow quit Claude Desktop fully (right-click its tray icon, Quit) and open it again.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
