"""Build the extension from the exact MSI staging tree and test its stdio interface."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import json
import zipfile
import tempfile

folder = Path(sys.argv[1]).resolve()
stage = folder / "files"
manifest = Path(__file__).with_name("manifest.json")
version = json.loads(manifest.read_bytes())["version"]
if not (stage/"python.exe").is_file():
    raise ValueError("Run packaging/build.py first")
with tempfile.TemporaryDirectory(dir=folder) as temp:
    folder = Path(temp)
    dest=folder/f"LocalCommander-Community-{version}-win-x64.mcpb"
    with zipfile.ZipFile(dest,"w") as archive:
        def add(name,data):
            info=zipfile.ZipInfo(name)
            info.create_system=0
            info.external_attr=32
            archive.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED)
        add("manifest.json",manifest.read_bytes().replace(b"\r\n",b"\n"))
        add("server/start.py",Path(__file__).with_name("start.py").read_bytes().replace(b"\r\n",b"\n"))
        for item in sorted(stage.rglob("*")):
            if not item.is_file():
                continue
            path=item.relative_to(stage).as_posix()
            if path.startswith("tunnel/") and path.lower().endswith(".exe"):
                continue
            add("server/"+path,item.read_bytes())
    unpacked=folder/"Test bundle"
    with zipfile.ZipFile(dest) as archive:
        archive.extractall(unpacked)
    project=folder/"Test project"
    project.mkdir()
    (project/"note.txt").write_text("LC-INSIDE")
    (folder/"outside.txt").write_text("LC-OUTSIDE")
    (project/"Example").mkdir()
    metadata=json.loads((unpacked/"manifest.json").read_bytes())
    config=metadata["server"]["mcp_config"]
    defaults={k:v["default"] for k,v in metadata["user_config"].items() if "default" in v}

    def smoke(calls=(), invalid=False, **settings):
        values=dict(defaults, project=str(project), terms="ACCEPT")
        values.update(settings)
        cmd=[]
        for arg in [config["command"],*config["args"]]:
            arg=arg.replace("${__dirname}",str(unpacked))
            for key,value in values.items():
                arg=arg.replace("${user_config."+key+"}",value)
            cmd.append(arg)
        requests=[("initialize",{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"smoke","version":"1"}}),
                  ("notifications/initialized",{}),("tools/list",{})]
        requests.extend(("tools/call",{"name":name,"arguments":args}) for name,args in calls)
        data="".join(json.dumps(dict(jsonrpc="2.0",method=m,params=p,**({} if i==1 else {"id":i})))+"\n"
                     for i,(m,p) in enumerate(requests))
        out=subprocess.run(cmd,input=data.encode(),capture_output=True,timeout=30)
        if invalid:
            if out.returncode==0 or out.stdout:
                raise ValueError("Invalid configuration accepted")
            return
        if out.returncode:
            raise RuntimeError(out.stderr.decode("utf8","replace"))
        results={r["id"]:r for r in map(json.loads,out.stdout.splitlines())}
        names={t["name"] for t in results[2]["result"]["tools"]}
        print(values["profile"],values["scope"],len(names),flush=True)
        if results[0]["result"]["serverInfo"]["version"]!=version:
            raise ValueError("Unexpected Community engine")
        return names,results

    read,r=smoke([("read_file",{"path":"note.txt"}),("read_file",{"path":"../outside.txt"}),
                  ("start_process",{}),("create_file",{})])
    if (len(read)!=25 or "LC-INSIDE" not in str(r[3]) or "LC-OUTSIDE" in str(r[4]) or
        not r[4].get("result",{}).get("isError") or any(r[i]["error"]["code"]!=-32602 for i in (5,6))):
        raise ValueError("Read isolation failed")
    compact,result=smoke([("read_text",{"page":{"path":"note.txt"}})],catalog="compact")
    if len(compact)!=13 or "LC-INSIDE" not in str(result[3]) or "read_file" in compact:
        raise ValueError("Compact catalog failed")
    edit,_=smoke(profile="edit")
    develop,_=smoke(profile="develop")
    desktop,_=smoke(profile="desktop")
    full,r=smoke([("desktop_request_status",{})],profile="full",language="ru")
    group,_=smoke(profile="full",scope="all")
    if not (read < edit < develop and {"edit_file","create_file"} <= edit-read
            and {"start_process","git_status","credential_query"} <= develop-edit
            and "desktop_request" in desktop and full==develop|desktop and len(full)==55
            and group==full|{"project_find","project_list"} and "idle" in str(r[3])):
        raise ValueError("Unexpected profile tools or active desktop")
    for bad in [dict(catalog="unknown"),dict(catalog="compact",profile="full"),
                dict(catalog="compact",scope="all"),dict(profile="--full"),dict(scope="*"),dict(language="xx"),
                dict(profile="desktop",scope="all"),dict(terms="")]:
        smoke(invalid=True,**bad)
    output=folder.parent/dest.name
    if output.exists():
        if output.read_bytes()!=dest.read_bytes():
            raise FileExistsError(output)
    else:
        dest.rename(output)
    print(output,sha256(output.read_bytes()).hexdigest())
