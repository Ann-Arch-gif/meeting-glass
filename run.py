"""Launcher. start.bat runs this. If something breaks, the reason is in error.log."""

import sys
import traceback
from pathlib import Path

if __name__ == "__main__":
    try:
        from meeting_glass.app import main

        sys.exit(main())
    except Exception:
        Path(__file__).with_name("error.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise
