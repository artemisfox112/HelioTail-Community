"""Complete before/after coverage for long inputs, including deletions and long lines."""
import difflib
import hashlib
import json

PAGE=32000
WINDOW=120


def _large_ranges(left,right):
    """Align exact lines only. Never run a quadratic matcher over a large file."""
    i=j=x=y=0
    end,stop=len(left),len(right)
    while i<end and j<stop and left[i]==right[j]:
        x+=len(left[i])
        i+=1
        j+=1
    y=x
    while i<end and j<stop and left[end-1]==right[stop-1]:
        end-=1
        stop-=1

    # Unique lines can resynchronise distant edits. Ambiguous regions remain
    # in the review, even when they have no usable anchor at all.
    positions={}
    if i<end:
        for index in range(j,stop):
            line=right[index]
            positions[line]=None if line in positions else index
    start_x,start_y=x,y
    while i<end:
        line=left[i]
        match=j if j<stop and right[j]==line else positions.get(line)
        if match is not None and match>=j:
            while j<match:
                y+=len(right[j])
                j+=1
            if (start_x,start_y)!=(x,y):
                yield start_x,x,start_y,y
            y+=len(line)
            j+=1
            start_x,start_y=x+len(line),y
        x+=len(line)
        i+=1
    y+=sum(map(len,right[j:stop]))
    if (start_x,start_y)!=(x,y):
        yield start_x,x,start_y,y


def _by_index(left,right):
    x=y=0
    for old,new in zip(left,right):
        if old!=new:
            yield x,x+len(old),y,y+len(new)
        x+=len(old)
        y+=len(new)


def ranges(a,b,*,legacy=False):
    left=a.splitlines(True)
    right=b.splitlines(True)
    if len(left)==len(right):
        # A distant insertion and deletion can leave the line count unchanged.
        # Keep positional comparison when it costs less (e.g. repetitive text).
        if not legacy and len(left)>6000:
            def cost(spans):
                return sum(i-x+k-y+96 for x,i,y,k in _context(a,b,spans))
            direct=cost(_by_index(left,right))
            if direct>2*WINDOW*4 and cost(_large_ranges(left,right))<direct:
                yield from _large_ranges(left,right)
                return
        yield from _by_index(left,right)
        return
    if len(left)+len(right)>12000:
        if legacy:
            yield 0,len(a),0,len(b)
        else:
            yield from _large_ranges(left,right)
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


def _context(a,b,spans):
    last=None
    for x,i,y,k in spans:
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


def windows(a,b,*,legacy=False):
    yield from _context(a,b,ranges(a,b,legacy=legacy))


def pages(sources,drafts,*,legacy=False):
    """Short files are included in full in both prompts. Only page the remaining changes."""
    limit=48000//len(sources)
    result=[[]]
    used=0
    for path,a in sources.items():
        b=drafts[path]
        if a==b or max(len(a),len(b))<=limit:
            continue
        for x,i,y,k in windows(a,b,legacy=legacy):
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
