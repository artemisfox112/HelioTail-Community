"""Only read public release data and emit reviewed files for the submission task."""
import os, json
from pathlib import Path
import urllib.request as http
from prepare import api, src, path, key, check, prepare

def read(url):
    assert url.startswith(api)
    request = http.Request(url, headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]})
    with http.urlopen(request, timeout=40) as response:
        return json.load(response)

def main():
    versions = []
    for page in range(1, 11):
        releases = read(api + src + f"/releases?per_page=100&page={page}")
        for r in releases:
            if not r["draft"] and any(a["name"].endswith(".msi") for a in r["assets"]):
                versions.append(r["tag_name"].removeprefix("v"))
        if len(releases) < 100:
            break
    else:
        raise RuntimeError("Too many releases")
    v = max(versions, key=key)
    master = api + "microsoft/winget-pkgs/"
    old = max((x["name"] for x in read(master+"contents/"+path) if x["type"]=="dir"), key=key)
    print("Release", v, "Microsoft master", old)
    if key(v) <= key(old):
        return
    sha = read(api+src+"/commits/v"+v)["sha"]
    runs = read(api+src+"/actions/workflows/windows.yml/runs?event=push&status=success&head_sha="+sha)["workflow_runs"]
    check(any(r["head_sha"]==sha and r["head_branch"]=="main" for r in runs), "No successful main build")
    print("Verified build", sha)
    if not prepare(v):
        return
    folder = Path(__file__).parent/"prepared"/v
    if folder.exists():
        files = {f.name:f.read_text(encoding="utf8") for f in folder.glob("*.yaml")}
        check(len(files)==4, "Expected four files")
        for name, body in sorted(files.items()):
            print("MANIFEST", json.dumps([name,body]))
        print("READY", v)

if __name__ == "__main__":
    main()
