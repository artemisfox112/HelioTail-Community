"""Read the installer tables and extract the embedded cabinet without installing."""
import csv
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


folder=Path(sys.argv[1]).resolve()
with (folder/"files.csv").open(encoding="utf-8",newline="") as stream:
    manifest={k:(path,digest) for k,path,digest in csv.reader(stream)}
packages=sorted(folder.glob("*.msi"))
assert len(packages)==2
for package in packages:
    db=H()
    check(msi.MsiOpenDatabaseW(str(package),None,ref(db)))
    try:
        props=dict(rows("SELECT `Property`,`Value` FROM `Property`"))
        assert props["ProductLanguage"]==("1049" if package.stem.endswith("ru") else "1033")
        assert "ALLUSERS" not in props and props["WIXUI_EXITDIALOGOPTIONALCHECKBOX"]=="1"
        assert any(a=="LaunchSetup" and s=="GuiPython" and "configure.py" in t for a,s,t in
                   rows("SELECT `Action`,`Source`,`Target` FROM `CustomAction`"))
        assert any("pythonw.exe" in a and "configure.py" in b for a,b in rows("SELECT `Target`,`Arguments` FROM `Shortcut`"))
        events=list(rows("SELECT `Dialog_`,`Control_`,`Event`,`Argument` FROM `ControlEvent`"))
        assert ["ExitDialog","Finish","DoAction","LaunchSetup"] in events
        assert ["FirstRun","Install","EndDialog","Return"] in events
        dirs={a:(b,n.split("|")[-1]) for a,b,n in rows("SELECT `Directory`,`Directory_Parent`,`DefaultDir` FROM `Directory`")}
        components=dict(rows("SELECT `Component`,`Directory_` FROM `Component`"))
        found={}
        for key,component,name in rows("SELECT `File`,`Component_`,`FileName` FROM `File`"):
            path=name.split("|")[-1]
            parent=components[component]
            while parent!="INSTALLDIR":
                parent,n=dirs[parent]
                path=n+"/"+path
            assert manifest[key][0]==path
            found[key]=path
        assert found.keys()==manifest.keys()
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
    target=folder/("Тест MSI "+package.stem[-2:])
    target.mkdir()
    subprocess.run([os.path.join(os.environ["SystemRoot"],"System32","expand.exe"),str(cab),"-F:*","."],cwd=target,
                   check=True,stdout=subprocess.DEVNULL)
    assert set(p.name for p in target.iterdir())==set(manifest), (len(list(target.iterdir())),len(manifest))
    for key,(path,digest) in manifest.items():
        src=target/key
        assert sha256(src.read_bytes()).hexdigest()==digest,path
        dest=target/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        src.rename(dest)
    combined=(target/"THIRD-PARTY-NOTICES.txt").read_bytes()
    assert combined.endswith((target/"SUPPLEMENTAL-NOTICES.txt").read_bytes())
    for name in ("LICENSE","LICENSE.txt","THIRD_PARTY.md","tunnel/NOTICE","tunnel/LICENSE",
                 "notices/Pillow/LICENSE","notices/pypdf/LICENSE","tcl/tk8.6/license.terms"):
        data=(target/name).read_bytes().decode("utf-8-sig").encode()
        assert len(data)>100 and data in combined,name
    print(package.name,len(manifest),sha256(package.read_bytes()).hexdigest(),flush=True)
