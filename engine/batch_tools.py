"""Bounded read-only batch helpers; every path uses the existing workspace checks."""
import time
from pathlib import Path
NAMES=frozenset({"file_info_batch","read_ranges","project_overview"})
def register(tool,string,number,path_arg):
    tool("file_info_batch","Get metadata and optionally SHA-256 for up to 16 files, with per-file errors. Hashes limited to 16 MiB total.","paths",paths=dict(type="array",items=path_arg,minItems=1,maxItems=16),include_hash=dict(type="boolean"))
    span=dict(type="object",properties=dict(path=path_arg,start_line=number(1,1048576),lines=number(1,100),
        query=string(256,minLength=1),if_sha256=string(64,pattern="^[0-9a-f]{64}$")),
        required=["path","start_line","lines"],additionalProperties=False)
    options=dict(ranges=dict(type="array",items=span,minItems=1,maxItems=8),compact=dict(type="boolean"))
    help_text=(" Up to 8 ranges. Each has path, start_line (1-based), lines. Add query for a case-insensitive literal search (lines limits hits). "
        "compact=true returns excerpt lines as strings with start_line and clipped_lines. Per-range if_sha256 skips unchanged content only when you already have that exact range.")
    tool("read_ranges","Batch UTF-8 reads and searches with SHA-256, next_line and per-range errors."+help_text,"ranges",**options)
    tool("project_overview","Inspect top-level names and build markers. Optional ranges relative to this folder. compact=true returns names with / for directories and a marker size map."+help_text,path=path_arg,**options)
def err(e):
    return str(e) if type(e) is ValueError and str(e).replace("_","").isupper() and len(str(e))<48 else type(e).__name__
def perform(w,name,args):
    if name=="file_info_batch":
        rows=[]
        budget=16*1024*1024
        for rel in args["paths"]:
            try:
                info=w.perform("file_info",dict(path=rel))
                if args.get("include_hash") and not info["directory"]:
                    if info["bytes"]>budget:info["hash_skipped"]="BUDGET"
                    else:
                        from binary_transfer import hash_file
                        from file_pages import fingerprint
                        with w.path(rel).open("rb") as f:
                            rev=fingerprint(f)
                            if rev[1]!=info["bytes"]:raise ValueError("STALE_REVISION")
                            budget-=rev[1]
                            sha=hash_file(f,rev[1])
                            if fingerprint(f)!=rev:raise ValueError("STALE_REVISION")
                        info.update(sha256=sha,hashed_bytes=rev[1])
                rows.append(dict(requested_path=rel,**info))
            except (OSError,ValueError) as e:
                rows.append(dict(requested_path=rel,error=err(e)))
        return dict(files=rows,remaining_hash_budget=budget)
    if name=="read_ranges":return ranges(w,args)
    if name=="project_overview":
        folder=w.path(args.get("path","."))
        if not folder.is_dir():raise ValueError("NOT_DIRECTORY")
        markers=[]
        for marker in ("README.md","AGENTS.md","package.json","pyproject.toml","requirements.txt","Cargo.toml","go.mod","CMakeLists.txt","Dockerfile","compose.yaml","wrangler.toml","wrangler.jsonc","netlify.toml","railway.json","Makefile","tsconfig.json"):
            try:
                p=w.path(str((folder/marker).relative_to(w.root)))
                if p.is_file():markers.append(dict(name=marker,bytes=p.stat().st_size))
            except (ValueError,OSError):pass
        result=w.directory_page(folder,0,80)
        entries=result["entries"][:80]
        compact=args.get("compact",False)
        if compact:
            entries=[e["name"]+("/" if e["directory"] else "") for e in entries]
            markers={e["name"]:e["bytes"] for e in markers}
        rel=str(folder.relative_to(w.root))
        out=dict(path=rel,markers=markers,entries=entries,truncated=result["next_offset"] is not None or len(result["entries"])>80)
        if "ranges" in args:out.update(ranges(w,args,rel))
        return out
    raise ValueError("BAD_CALL")


def ranges(w,args,base="."):
    """Read each unique file once per request. Never retain text between grants or calls."""
    import hashlib,re
    compact=args.get("compact",False)
    rows=[]
    remaining=24000
    cache={}
    for span in args["ranges"]:
        rel=span["path"]
        if remaining<=0:
            rows.append(dict(path=rel,error="OUTPUT_BUDGET"))
            continue
        try:
            if rel not in cache:
                # Avoid normalizing traversal, drive letters or separators before w.path.
                full=rel if base=="." else base+"/"+rel
                data,text=w.read(w.path(full))
                cache[rel]=(hashlib.sha256(data).hexdigest(),text)
            sha,text=cache[rel]
            row=dict(path=rel,sha256=sha)
            if span.get("if_sha256")==sha:
                row["unchanged"]=True
                if compact:row.pop("sha256")
                rows.append(row)
                continue
            start=span["start_line"]-1
            count=span["lines"]
            if "query" in span:
                pattern=re.compile(re.escape(span["query"]),re.I)
                matches=[]
                lines=text.splitlines()
                row.update(matches=matches,next_line=None)
                for index in range(start,len(lines)):
                    line=lines[index]
                    m=pattern.search(line)
                    if m is None:continue
                    begin=max(0,m.start()-80)
                    excerpt=line[begin:begin+512]
                    if len(excerpt)>remaining:
                        row.update(budget_truncated=True,next_line=index+1)
                        break
                    matches.append(dict(line=index+1,column=m.start()+1,text=excerpt,excerpt_start_column=begin+1))
                    remaining-=len(excerpt)
                    if len(matches)==count:
                        row["next_line"]=index+2 if index+1<len(lines) else None
                        break
            else:
                lines=text.splitlines(keepends=True)
                kept=[]
                clipped=[]
                used=0
                for index in range(start,min(start+count,len(lines))):
                    line=lines[index]
                    piece=line[:4096]
                    if used+len(piece)>16000:break
                    if len(piece)>remaining:
                        row["budget_truncated"]=True
                        break
                    if len(piece)<len(line):clipped.append(index+1)
                    kept.append(piece if compact else dict(line=index+1,text=piece,truncated=len(piece)<len(line)))
                    used+=len(piece)
                    remaining-=len(piece)
                end=start+len(kept)
                row.update(lines=kept,total_lines=len(lines),next_line=end+1 if end<len(lines) else None)
                if compact:row.update(start_line=start+1,clipped_lines=clipped)
            rows.append(row)
        except (ValueError,OSError) as exc:rows.append(dict(path=rel,error=err(exc)))
    return dict(ranges=rows,remaining_character_budget=remaining)
