"""Pass only validated settings to the bundled Community stdio server."""
import re
import runpy
import sys
from pathlib import Path

if len(sys.argv) not in (3, 6, 7) or sys.argv[1] != "ACCEPT":
    sys.exit("Review the Microsoft runtime terms and type ACCEPT in extension settings.")

root = sys.argv[2]
profile, scope, language = sys.argv[3:6] or ("read", "single", "en")
if profile not in ("read", "edit", "develop", "desktop", "full"):
    sys.exit("Choose read, edit, develop, desktop or full.")
if language not in ("en", "ru"):
    sys.exit("Choose en or ru.")
if scope != "single" and (profile == "desktop" or
                          (scope != "all" and not re.fullmatch("[a-f0-9]{64}", scope))):
    sys.exit("Choose single, all or a saved selection hash. Desktop requires single.")

catalog = sys.argv[6] if len(sys.argv)==7 else "standard"
if catalog not in ("standard", "compact") or (catalog=="compact" and (profile!="read" or scope!="single")):
    sys.exit("Choose standard, or use compact with read and single.")

server = Path(__file__).with_name("community.py")
sys.argv = [str(server), "--profile", profile, "--lang", language, "--root=" + root]
if catalog=="compact":
    sys.argv.append("--compact-catalog")
if scope != "single":
    sys.argv.append("--all-projects")
    if scope != "all":
        sys.argv.extend(["--selection", scope])
runpy.run_path(str(server), run_name="__main__")
