"""Complete before/after coverage for long inputs, including deletions and long lines."""
import difflib
import hashlib
import json

PAGE=32000
WINDOW=120


def ranges(a,b):
    # Equal-sized line sets allow a linear scan even for repeated generated rows.
    left=a.splitlines(True)
    right=b.splitlines(True)
    if len(left)==len(right):
        x=y=0
        for old,new in zip(left,right):
            if old!=new:
                yield x,x+len(old),y,y+len(new)
            x+=len(old)
            y+=len(new)
        return
    if len(left)+len(right)>12000:
        yield 0,len(a),0,len(b)
        return
    from itertools import accumulate
    lc=list(accumulate(map(len,left),initial=0))
    rc=list(accumulate(map(len,right),initial=0))
    x=y=0
    for block in difflib.SequenceMatcher(None,left,right).get_matching_blocks():
        i=block.a
        if x!=i or y!=block.b:
            yield lc[x],lc[i],rc[y],rc[block.b]
        x,y=i+block.size,block.b+block.size


def windows(a,b):
    last=None
    for x,i,y,k in ranges(a,b):
        x,y=max(0,x-WINDOW),max(0,y-WINDOW)
        i,k=min(len(a),i+WINDOW),min(len(b),k+WINDOW)
        if last and (x<=last[1] or y<=last[3]):
            last=last[0],i,last[2],k
        else:
            if last:
                yield last
            last=x,i,y,k
    if last:
        yield last


def pages(sources,drafts):
    """Short files are included in full in both prompts. Only page the remaining changes."""
    limit=48000//len(sources)
    result=[[]]
    used=0
    for path,a in sources.items():
        b=drafts[path]
        if a==b or max(len(a),len(b))<=limit:
            continue
        for x,i,y,k in windows(a,b):
            while x<i or y<k:
                old=a[x:min(i,x+11000)]
                new=b[y:min(k,y+11000)]
                row=dict(path=path,old_offset=x,new_offset=y,before=old,after=new)
                cost=len(json.dumps(row,ensure_ascii=False))
                if cost>PAGE:
                    old,new=old[:2000],new[:2000]
                    row.update(before=old,after=new)
                    cost=len(json.dumps(row,ensure_ascii=False))
                if result[-1] and used+cost>PAGE:
                    result.append([])
                    used=0
                result[-1].append(row)
                used+=cost
                x+=len(old)
                y+=len(new)
    return result


def stamp(role,j,sources,drafts):
    payload=[role,j["round"],j["version"],sources,drafts]
    return hashlib.sha256(json.dumps(payload,ensure_ascii=False).encode()).hexdigest()


def credit(sources,rounds,integrator):
    return (sum(map(len,sources.values()))//10000)*rounds*(1+int(bool(integrator)))
