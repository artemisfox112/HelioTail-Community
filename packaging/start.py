"""Launch the bundled read-only profile with exactly one user-selected folder."""
import runpy
import sys
from pathlib import Path

if len(sys.argv) != 3 or sys.argv[1] != "ACCEPT":
    sys.exit("Review the Microsoft runtime terms and type ACCEPT in extension settings.")
server = Path(__file__).with_name("community.py")
sys.argv = [str(server), "--profile", "read", "--root", sys.argv[2]]
runpy.run_path(str(server), run_name="__main__")
