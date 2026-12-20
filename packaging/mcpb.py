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
    dest=folder.parent/"LocalCommander-Community-1.0.0-beta.2-win-x64.mcpb"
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
    config=json.loads((unpacked/"manifest.json").read_text())["server"]["mcp_config"]
    cmd=[s.replace("${__dirname}",str(unpacked)).replace("${user_config.project}",str(project))
          .replace("${user_config.terms}","ACCEPT") for s in [config["command"],*config["args"]]]
    requests=[("initialize",{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"smoke","version":"1"}}),
              ("notifications/initialized",{}),("tools/list",{})]
    for name in ("note.txt","../outside.txt"):
        requests.append(("tools/call",{"name":"read_file","arguments":{"path":name}}))
    data="".join(json.dumps(dict(jsonrpc="2.0",method=m,params=p,**({} if i==1 else {"id":i})))+"\n"
                 for i,(m,p) in enumerate(requests))
    out=subprocess.run(cmd,input=data.encode(),stdout=subprocess.PIPE,timeout=30,check=True)
    results={r["id"]:r for r in map(json.loads,out.stdout.splitlines())}
    names={t["name"] for t in results[2]["result"]["tools"]}
    print(len(names),results[3],results[4])
    if (results[0]["result"]["serverInfo"]["version"]!="1.0.0-beta.2" or
        names.intersection({"edit_file","start_process","create_file"}) or
        "LC-INSIDE" not in str(results[3]) or "LC-OUTSIDE" in str(results[4]) or
        not ("error" in results[4] or results[4]["result"].get("isError"))):
        raise ValueError("Unexpected MCP response")
    print(dest,sha256(dest.read_bytes()).hexdigest())
