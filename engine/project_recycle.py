"""Reversible local project trash. No permanent deletion or remote restore."""
from pathlib import Path
import os,json,secrets,stat,time
from datetime import datetime,timezone

TRASH=".lc-trash"
NAMES=frozenset({"recycle_file","recycle_directory"})
def ordinary_dir(p):
    s=p.lstat()
    return p.resolve()==p and stat.S_ISDIR(s.st_mode) and not s.st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT

def inspect_tree(w,p):
    # Reject protected descendants, links, special files, and overly large trees.
    todo=[p];count=0;deadline=time.monotonic()+3
    while todo:
        current=todo.pop()
        with os.scandir(current) as entries:
            for entry in entries:
                count+=1
                if count>3000 or time.monotonic()>deadline:raise ValueError("RECYCLE_TREE_LIMIT")
                child=w.path(str(Path(entry.path).relative_to(w.root)))
                if child.is_dir():todo.append(child)
    return count

def perform(w,name,args):
    p=w.path(args["path"])
    if p==w.root:raise ValueError("RECYCLE_ROOT_FORBIDDEN")
    if name=="recycle_file":
        if not p.is_file():raise ValueError("NOT_FILE")
        if w.perform("file_hash",{"path":args["path"]})["sha256"]!=args["sha256"]:raise ValueError("HASH_MISMATCH")
        count=1
    else:
        if not p.is_dir():raise ValueError("NOT_DIRECTORY")
        count=inspect_tree(w,p)
    trash=w.root/TRASH
    try:trash.mkdir()
    except FileExistsError:pass
    if not ordinary_dir(trash):raise ValueError("RECYCLE_UNSAFE")
    slot=trash/secrets.token_hex(16)
    slot.mkdir()
    payload=slot/"payload"
    record=slot/"restore.json"
    try:
        # Metadata is written before the rename. A failed operation does not
        # delete user files; an interrupted one can be inspected locally.
        with record.open("x",encoding="utf-8") as f:
            json.dump(dict(original=str(p.relative_to(w.root)),created=datetime.now(timezone.utc).isoformat(),directory=name=="recycle_directory",entries=count),f,ensure_ascii=False,indent=2)
            f.flush();os.fsync(f.fileno())
        if w.path(args["path"])!=p or not ordinary_dir(trash) or not ordinary_dir(slot):
            raise ValueError("RECYCLE_UNSAFE")
        if name=="recycle_file":
            if w.perform("file_hash",{"path":args["path"]})["sha256"]!=args["sha256"]:raise ValueError("HASH_MISMATCH")
        else:inspect_tree(w,p)
        # Windows rename is exclusive, same-volume, and preserves the payload.
        os.rename(p,payload)
    except BaseException:
        # Only clean up our own empty metadata slot, never a moved payload.
        if not payload.exists():
            try:record.unlink(missing_ok=True);slot.rmdir()
            except OSError:pass
        raise
    return dict(recycled=True,entries=count,trash_id=slot.name,local_recovery=".lc-trash/"+slot.name)


def restore(w,slot_id):
    """Owner UI only. Never replace a file or restore through links."""
    import re
    if not re.fullmatch("[0-9a-f]{32}",slot_id):raise ValueError("BAD_SLOT")
    base=w.root/TRASH
    slot=base/slot_id
    if not ordinary_dir(base) or not ordinary_dir(slot):raise ValueError("RECYCLE_UNSAFE")
    meta=slot/"restore.json"
    payload=slot/"payload"
    for p in (meta,payload):
        st=p.lstat()
        if p.resolve()!=p or st.st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("RECYCLE_UNSAFE")
        if not stat.S_ISDIR(st.st_mode) and (not stat.S_ISREG(st.st_mode) or st.st_nlink!=1):
            raise ValueError("RECYCLE_UNSAFE")
    if meta.stat().st_size>8192:raise ValueError("BAD_METADATA")
    row=json.loads(meta.read_text("utf8"))
    rel=row["original"]
    if not isinstance(rel,str) or not rel or Path(rel).is_absolute():raise ValueError("BAD_METADATA")
    dest=w.path(rel)
    if dest.exists() or not dest.parent.is_dir():raise ValueError("TARGET_EXISTS")
    if payload.is_dir():
        from workspace import Workspace
        inspect_tree(Workspace(payload),payload)
    os.rename(payload,dest)
    try:
        meta.unlink()
        slot.rmdir()
    except OSError:pass
    return dest
