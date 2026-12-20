import stat,json,re
from pathlib import Path

def bounded_text(p,limit):
    if p.resolve()!=p or not p.is_file():return None
    st=p.lstat()
    if st.st_nlink!=1 or st.st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT or st.st_size>limit:return None
    with p.open("rb") as f:raw=f.read(limit+1)
    if len(raw)>limit:return None
    return raw.decode("utf-8")

def metadata(root):
    row={}
    try:
        text=bounded_text(root/"package.json",65536)
        if text:
            obj=json.loads(text)
            version=obj.get("version") if isinstance(obj,dict) else None
            if isinstance(version,str) and re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6}){1,3}(?:[-+][A-Za-z0-9.-]{1,48})?",version):row["version"]=version
    except (OSError,ValueError,TypeError):pass
    # Inspect only canonical local HEAD/ref metadata. Never follow gitfiles,
    # alternates, config or external commands.
    git=root/".git"
    try:
        if git.resolve()!=git or not git.is_dir() or git.lstat().st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT:return row
        head=bounded_text(git/"HEAD",1024)
        if head is None:return row
        head=head.strip()
        if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}",head):
            row["head"]=head
        elif head.startswith("ref: refs/heads/"):
            ref=head[5:]
            branch=ref[len("refs/heads/"):]
            if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*",branch) or any(x in (".","..") or x.endswith(".") for x in branch.split("/")):return row
            row["branch"]=branch
            sha=bounded_text(git/ref,1024)
            if sha is not None and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}",sha.strip()):row["head"]=sha.strip()
            elif sha is None:
                packed=bounded_text(git/"packed-refs",1024*1024)
                if packed:
                    for line in packed.splitlines():
                        fields=line.split(" ")
                        if len(fields)==2 and fields[1]==ref and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}",fields[0]):
                            row["head"]=fields[0]
                            break

    except (OSError,ValueError):pass
    return row
