"""Local group presets: saved folder selections, never saved permission grants."""
import json
import os
import secrets
from pathlib import Path
from credential_vault import ordinary

MAX_GROUPS=32
def validate(rows):
    if not isinstance(rows,list) or len(rows)>MAX_GROUPS:raise ValueError("GROUP_STORE")
    names=set()
    out=[]
    for row in rows:
        if type(row) is not dict or set(row)!={"name","folders"}:raise ValueError("GROUP_FORMAT")
        name,folders=row["name"],row["folders"]
        if type(name) is not str or not name.strip() or len(name)>64 or not name.isprintable() or name.casefold() in names:
            raise ValueError("GROUP_NAME")
        if type(folders) is not list or not 1<=len(folders)<=300:raise ValueError("GROUP_LIMIT")
        seen=set()
        for f in folders:
            if type(f) is not str or not f or len(f)>128 or not f.isprintable() or Path(f).name!=f or f in (".","..") or any(c in f for c in "/\\:") or os.path.isreserved(f) or f.casefold() in seen:
                raise ValueError("GROUP_FOLDER")
            seen.add(f.casefold())
        names.add(name.casefold())
        out.append(dict(name=name,folders=list(folders)))
    return out

def load(base):
    p=Path(base)/"project-groups.json"
    if not p.exists():return []
    if not ordinary(p) or p.stat().st_size>512000:raise ValueError("GROUP_STORE")
    return validate(json.loads(p.read_text(encoding="utf-8")))

def save(base,rows):
    base=Path(base)
    if not base.is_dir() or base.resolve()!=base.absolute():raise ValueError("GROUP_STORE")
    rows=validate(rows)
    p=base/"project-groups.json"
    if p.exists() and not ordinary(p):raise ValueError("GROUP_STORE")
    tmp=base/("groups-"+secrets.token_hex(8)+".tmp")
    try:
        with tmp.open("x",encoding="utf-8") as f:
            json.dump(rows,f,ensure_ascii=False,indent=2)
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)

def resolve_preset(row,eligible):
    # Never auto-add a new matching directory or substitute a missing folder.
    valid=validate([row])[0]
    byname={p.name.casefold():p for p in eligible}
    selected=[];missing=[]
    for name in valid["folders"]:
        p=byname.get(name.casefold())
        if p is None:missing.append(name)
        else:selected.append(p)
    return selected,missing
