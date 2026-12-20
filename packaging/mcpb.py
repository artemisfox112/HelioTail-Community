"""Build and smoke-test the Windows MCPB without installing the MSI."""
import ctypes as c
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

msi=c.WinDLL("msi")
H=c.c_uint
ref=c.byref


def check(code):
    if code:
        raise OSError("MSI error "+str(code))


def query(sql):
    view=H()
    check(msi.MsiDatabaseOpenViewW(db,sql,ref(view)))
    try:
        check(msi.MsiViewExecute(view,0))
        while True:
            row=H()
            r=msi.MsiViewFetch(view,ref(row))
            if r==259:
                break
            check(r)
            try:
                yield row
            finally:
                msi.MsiCloseHandle(row)
    finally:
        msi.MsiCloseHandle(view)


def rows(sql):
    for row in query(sql):
        result=[]
        for i in range(1,msi.MsiRecordGetFieldCount(row)+1):
            buf=c.create_unicode_buffer(4096)
            n=H(len(buf))
            check(msi.MsiRecordGetStringW(row,i,buf,ref(n)))
            result.append(buf.value)
        yield result


import json
import zipfile
import tempfile

folder = Path(sys.argv[1]).resolve()
package = folder / "lc.msi"
if sha256(package.read_bytes()).hexdigest() != "64d25fd1536c0a0fd533dd3d2a57dee3be9691a9034a0082e9e489c0483d88c5":
    raise ValueError("Expected the published English beta.2 x64 MSI")
with tempfile.TemporaryDirectory(dir=folder) as temp:
    folder = Path(temp)
    db=H()
    check(msi.MsiOpenDatabaseW(str(package),None,ref(db)))
    try:
        dirs={a:(b,n.split("|")[-1]) for a,b,n in rows("SELECT `Directory`,`Directory_Parent`,`DefaultDir` FROM `Directory`")}
        components=dict(rows("SELECT `Component`,`Directory_` FROM `Component`"))
        found={}
        for key,component,name in rows("SELECT `File`,`Component_`,`FileName` FROM `File`"):
            path=name.split("|")[-1]
            parent=components[component]
            while parent!="INSTALLDIR":
                parent,n=dirs[parent]
                path=n+"/"+path
            found[key]=path
        cab=folder/(package.stem+".cab")
        for record in query("SELECT `Data` FROM `_Streams` WHERE `Name`='community.cab'"):
            with cab.open("xb") as out:
                buf=c.create_string_buffer(65536)
                while True:
                    count=H(len(buf))
                    check(msi.MsiRecordReadStream(record,1,buf,ref(count)))
                    if count.value==0:
                        break
                    out.write(buf.raw[:count.value])
    finally:
        msi.MsiCloseHandle(db)
    target=folder/"server"
    target.mkdir()
    subprocess.run([os.path.join(os.environ["SystemRoot"],"System32","expand.exe"),str(cab),"-F:*","."],
                   cwd=target,check=True,stdout=subprocess.DEVNULL)
    if {p.name for p in target.iterdir()} != set(found):
        raise ValueError("Incomplete cabinet")
    dest=folder/"LocalCommander-Community-1.0.0-beta.3-win-x64.mcpb"
    manifest=Path(__file__).with_name("manifest.json")
    with zipfile.ZipFile(dest,"w") as archive:
        def add(name,data):
            info=zipfile.ZipInfo(name)
            info.create_system=0
            info.external_attr=32
            archive.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED)
        add("manifest.json",manifest.read_bytes().replace(b"\r\n",b"\n"))
        add("server/start.py",Path(__file__).with_name("start.py").read_bytes().replace(b"\r\n",b"\n"))
        for key,path in sorted(found.items()):
            if path.startswith("tunnel/") and path.lower().endswith(".exe"):
                continue
            add("server/"+path,(target/key).read_bytes())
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
        if results[0]["result"]["serverInfo"]["version"]!="1.0.0-beta.2":
            raise ValueError("Unexpected Community engine")
        return names,results

    read,r=smoke([("read_file",{"path":"note.txt"}),("read_file",{"path":"../outside.txt"}),
                  ("start_process",{}),("create_file",{})])
    if (len(read)!=25 or "LC-INSIDE" not in str(r[3]) or "LC-OUTSIDE" in str(r[4]) or
        not r[4].get("result",{}).get("isError") or any(r[i]["error"]["code"]!=-32602 for i in (5,6))):
        raise ValueError("Read isolation failed")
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
    for bad in [dict(profile="--full"),dict(scope="*"),dict(language="xx"),
                dict(profile="desktop",scope="all"),dict(terms="")]:
        smoke(invalid=True,**bad)
    output=folder.parent/dest.name
    if output.exists():
        if output.read_bytes()!=dest.read_bytes():
            raise FileExistsError(output)
    else:
        dest.rename(output)
    print(output,sha256(output.read_bytes()).hexdigest())
