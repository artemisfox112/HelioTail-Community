"""Opt-in snapshots of already-installed npm runtime dependencies. No install hooks."""
import hashlib
import json
from pathlib import Path
import re
import stat

NAME=re.compile(r"(?:@[a-zA-Z0-9_~-][\w.~-]*/)?[a-zA-Z0-9_~-][\w.~-]*",re.ASCII)
SUFFIXES={".js",".mjs",".cjs",".ts",".tsx",".jsx",".json",".css",".mts",".cts",
          ".svg",".jpg",".png",".webp",".woff",".woff2",".gif",".jpeg",".ttf"}


def plain(path,directory=False):
    st=path.lstat()
    if (getattr(st,"st_file_attributes",0)&0x400 or
            not (stat.S_ISDIR if directory else stat.S_ISREG)(st.st_mode)
            or not directory and (st.st_nlink!=1 or st.st_size>12*1024*1024)):
        raise ValueError("BAD_NPM_PATH")


def manifest(path):
    plain(path)
    data=path.read_bytes()
    obj=json.loads(data.decode("utf-8-sig"))
    if not isinstance(obj,dict):
        raise ValueError("BAD_NPM_MANIFEST")
    return obj,data


def resolve(packages,parent,name):
    if not NAME.fullmatch(name):
        raise ValueError("BAD_NPM_NAME")
    while True:
        key=(parent+"/" if parent else "")+"node_modules/"+name
        if key in packages:
            return key
        if not parent:
            return None
        parent=parent.rpartition("/node_modules/")[0]


def snapshot(root,expected=None):
    """Return bytes for private staging and a receipt for review/resume/apply."""
    try:
        meta,files=_collect(Path(root))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError) as exc:
        raise ValueError("NPM_UNAVAILABLE") from exc
    if expected is not None and expected!=meta:
        raise ValueError("NPM_CHANGED")
    return meta,files


def _collect(root):
    plain(root,True)
    project,raw=manifest(root/"package.json")
    lock,lockdata=manifest(root/"package-lock.json")
    packages=lock["packages"]
    deps=project.get("dependencies",{})
    if (lock["lockfileVersion"] not in (2,3) or not isinstance(deps,dict) or not deps
            or deps!=packages[""].get("dependencies")):
        raise ValueError("BAD_NPM_LOCK")
    h=hashlib.sha256(raw+b"\0"+lockdata)
    files={}
    total=0
    pending=[("",name,False) for name in deps]
    # Include matching installed declaration packages, but no project tooling.
    for name in deps:
        types="@types/"+name.lstrip("@").replace("/","__")
        if types in project.get("devDependencies",{}):
            pending.append(("",types,False))
    seen=set()
    while pending:
        parent,name,optional=pending.pop()
        key=resolve(packages,parent,name)
        if key is None:
            if optional:
                continue
            raise ValueError("MISSING_DEPENDENCY")
        if key in seen:
            continue
        row=packages[key]
        if row.get("link") or not row.get("version") or len(seen)>=400:
            raise ValueError("BAD_NPM_PACKAGE")
        base=root
        try:
            for part in key.split("/"):
                base=base/part
                plain(base,True)
        except FileNotFoundError:
            if optional:
                continue
            raise
        installed,_=manifest(base/"package.json")
        if installed.get("version")!=row["version"] or installed.get("name")!=row.get("name",name):
            raise ValueError("NPM_VERSION")
        seen.add(key)
        for group in ("dependencies","optionalDependencies","peerDependencies"):
            for child in row.get(group,{}):
                weak=(child in row.get("optionalDependencies",{}) or group=="peerDependencies" and
                      row.get("peerDependenciesMeta",{}).get(child,{}).get("optional"))
                pending.append((key,child,weak))
        dirs=[base]
        while dirs:
            for path in sorted(dirs.pop().iterdir()):
                if path.name.startswith(".") or path.name.lower()=="node_modules":
                    continue
                if path.is_dir():
                    plain(path,True)
                    dirs.append(path)
                elif path.suffix.lower() in SUFFIXES:
                    plain(path)
                    rel=path.relative_to(root).as_posix()
                    data=path.read_bytes()
                    total+=len(data)
                    if len(files)>=16000 or total>96*1024*1024:
                        raise ValueError("NPM_TOO_LARGE")
                    files[rel]=data
                    h.update(rel.encode()+b"\0"+hashlib.sha256(data).digest())
    return dict(digest=h.hexdigest(),count=len(seen),size=total),files


def stage(project,files):
    for rel,data in files.items():
        dest=project/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open("xb") as f:
            f.write(data)
