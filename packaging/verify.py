"""Read the installer tables and extract the embedded cabinet without installing."""
import csv
import ctypes as c
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
import subprocess
import sys

if not __debug__:
    raise RuntimeError("Run without optimization")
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


def check_welcome():
    width,height=map(int,next(rows("SELECT `Width`,`Height` FROM `Dialog` WHERE `Dialog`='FirstRun'")))
    controls={}
    for key,*fields in rows("SELECT `Control`,`X`,`Y`,`Width`,`Height` FROM `Control` WHERE `Dialog_`='FirstRun'"):
        x,y,w,h=map(int,fields)
        assert 0<=x<x+w<=width and 0<=y<y+h<=height,key
        controls[key]=(x,y,x+w,y+h)
    assert {"Install","Cancel","Info","RuntimeTerms"}<=controls.keys()
    for (a,(x,y,r,b)),(c,(u,v,s,t)) in combinations(controls.items(),2):
        assert r<=u or s<=x or b<=v or t<=y,(a,c)


folder=Path(sys.argv[1]).resolve()
version=json.loads(Path(__file__).with_name("manifest.json").read_bytes())["version"]
with (folder/"files.csv").open(encoding="utf-8",newline="") as stream:
    manifest={k:(path,digest) for k,path,digest in csv.reader(stream)}
packages=sorted(folder.glob("*.msi"))
assert {f.name for f in packages}=={f"HelioTail-Community-{version}-x64-{lang}.msi" for lang in ("ru","en")}
for package in packages:
    # updates.select rejects larger downloads.
    assert package.stat().st_size <= 90 * 1024 * 1024, package.name
    db=H()
    check(msi.MsiOpenDatabaseW(str(package),None,ref(db)))
    try:
        props=dict(rows("SELECT `Property`,`Value` FROM `Property`"))
        assert props["ProductVersion"]=="0.10.17" and props["ARPDISPLAYVERSION"]==version
        assert props["ProductCode"].upper()=="{2DC0CEDE-B383-4674-B464-1FE75EB93B40}"
        assert props["UpgradeCode"].upper()=="{7C9F3021-6BE7-4474-B482-62E6B132D9BB}"
        assert props["ProductLanguage"]==("1049" if package.stem.endswith("ru") else "1033")
        assert "ALLUSERS" not in props and props["WIXUI_EXITDIALOGOPTIONALCHECKBOX"]=="1"
        assert any(a=="LaunchSetup" and s=="GuiPython" and "configure.py" in t for a,s,t in
                   rows("SELECT `Action`,`Source`,`Target` FROM `CustomAction`"))
        assert any("pythonw.exe" in a and "configure.py" in b for a,b in rows("SELECT `Target`,`Arguments` FROM `Shortcut`"))
        events=list(rows("SELECT `Dialog_`,`Control_`,`Event`,`Argument` FROM `ControlEvent`"))
        assert ["ExitDialog","Finish","DoAction","LaunchSetup"] in events
        assert ["FirstRun","Install","EndDialog","Return"] in events
        check_welcome()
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
    notices={"LICENSE","LICENSE.txt","THIRD_PARTY.md","tunnel/NOTICE","tunnel/LICENSE",
             "notices/Pillow/LICENSE","notices/pypdf/LICENSE","tcl/tk8.6/license.terms",
             "notices/TEST-JS-NOTICES.txt"}
    for wheel in (target/"test-wheels").glob("*.whl"):
        directory=target/"notices"/wheel.name.split("-")[0]
        assert directory.is_dir() and any(directory.iterdir()),wheel.name
        notices.update(f.relative_to(target).as_posix() for f in directory.iterdir())
    for name in notices:
        data=(target/name).read_bytes().decode("utf-8-sig").encode()
        assert len(data)>100 and data in combined,name
    print(package.name,len(manifest),sha256(package.read_bytes()).hexdigest(),flush=True)
