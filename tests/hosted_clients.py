"""Use a fresh profile on GitHub Actions. No cloud API calls or credentials."""
import os
import sys
import subprocess
import tempfile
import json
from pathlib import Path
assert os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.environ.get("GITHUB_ACTIONS")=="true"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import clients
from configure import configuration

with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp).resolve()
    project=home/"Demo"
    project.mkdir()
    entry=next(iter(configuration(project,"read","en")["mcpServers"].values()))
    clients.probe(entry,"read")
    clients.plan(clients.locations(home,home)["gemini"],entry).apply()
    (home/".gemini"/"trustedFolders.json").write_text(json.dumps({str(project):"TRUST_FOLDER"}))
    env={**os.environ,"HOME":str(home),"USERPROFILE":str(home),"GEMINI_CLI_HOME":str(home),
         "CLAUDE_CONFIG_DIR":str(home/".claude"),"DISABLE_TELEMETRY":"1","NO_COLOR":"1",
         "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC":"1","CI":"true"}
    (home/".claude").mkdir()
    (home/".claude"/".claude.json").write_text(json.dumps({
        "mcpServers":{clients.KEY:entry},
        "projects":{key:{"hasTrustDialogAccepted":True} for key in {str(project),project.as_posix(),project.as_posix().lower()}}
    }))
    for app in ("gemini","claude"):
        try:
            result=subprocess.run(["cmd.exe","/d","/c",app+".cmd mcp list"],cwd=project,env=env,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,timeout=70)
            output=result.stdout.decode("utf8",errors="replace")
            print(app,result.returncode,output[-650:])
            if result.returncode or clients.KEY not in output or "connected" not in output.lower() or "disconnected" in output.lower():
                raise RuntimeError(app+" connection not verified")
        except subprocess.TimeoutExpired:
            raise RuntimeError(app+" probe timed out")
