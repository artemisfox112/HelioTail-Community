"""Opt-in checks, explicit install. No tokens or mutable download targets."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.request
from urllib.parse import urlparse
from clients import read,swap

REPO="artemisfox112/HelioTail-Community"
OWNER=319212730
API="https://api.github.com/repos/"+REPO
BASE="https://github.com/"+REPO+"/releases/download/"
MAX=90*1024*1024
_NUMBER=r"(0|[1-9][0-9]{0,4})"
_VERSION=re.compile(
    rf"{_NUMBER}\.{_NUMBER}\.{_NUMBER}"
    rf"(?:-(alpha|beta|rc)\.{_NUMBER}(?:\.{_NUMBER})?)?"
)


def version(v):
    m=_VERSION.fullmatch(v) if isinstance(v,str) else None
    if not m or (m[6] is not None and m[4]!="beta"):raise ValueError("VERSION")
    key=(*map(int,m.groups()[:3]),{"alpha":0,"beta":1,"rc":2,None:3}[m[4]],int(m[5] or 0))
    # A shorter prefix sorts first: beta.18 < beta.18.1 < beta.18.10 < beta.19.
    return key if m[6] is None else (*key,int(m[6]))


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        parsed=urlparse(newurl)
        if parsed.scheme!="https" or parsed.netloc not in ("github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"):
            raise ValueError("REDIRECT")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def fetch(url,cap):
    request=urllib.request.Request(url,headers={"User-Agent":"HelioTail-Community"})
    with urllib.request.build_opener(Redirect()).open(request,timeout=12) as reply:
        data=reply.read(cap+1)
        if len(data)>cap:raise ValueError("LIMIT")
        return data


def select(releases,current,language):
    candidates=[]
    installed=version(current)
    stable=installed[3]==3
    for r in releases:
        if not isinstance(r,dict) or r.get("draft") or (r.get("prerelease") and stable):continue
        tag=r.get("tag_name")
        if not isinstance(tag,str) or not tag.startswith("v"):continue
        try:v=version(tag[1:])
        except ValueError:continue
        if v<=installed or (stable and v[3]!=3):continue
        prefix="HelioTail" if v>=version("1.0.0-beta.7") else "LocalCommander"
        name=prefix+"-Community-"+tag[1:]+"-x64-"+language+".msi"
        url=BASE+tag+"/"+name
        for a in r["assets"]:
            if a["name"]!=name or a["browser_download_url"]!=url:continue
            if re.fullmatch("sha256:[0-9a-f]{64}",a.get("digest") or "") and 0<a["size"]<=MAX:
                candidates.append((v,tag,name,a["digest"][7:],a["size"]))
    return max(candidates,default=None)


def check(current,language):
    repo=json.loads(fetch(API,512000))
    if repo["owner"]["id"]!=OWNER or repo["full_name"].lower()!=REPO.lower():
        raise ValueError("SOURCE")
    return select(json.loads(fetch(API+"/releases?per_page=20",3000000)),current,language)


def download(candidate,directory):
    _,tag,name,digest,size=candidate
    buf=fetch(BASE+tag+"/"+name,size)
    if len(buf)!=size or hashlib.sha256(buf).hexdigest()!=digest:raise ValueError("DIGEST")
    directory.mkdir(exist_ok=True)
    if directory.resolve()!=directory:raise ValueError("PATH")
    target=directory/name
    if target.exists():
        if target.resolve()!=target or target.stat().st_size!=size or hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
            raise ValueError("CONFLICT")
        return target
    with tempfile.NamedTemporaryFile(dir=directory,delete=False) as f:
        tmp=Path(f.name)
        f.write(buf)
    try:tmp.rename(target)
    finally:tmp.unlink(missing_ok=True)
    return target


def install(path,candidate):
    if path.resolve()!=path or path.name!=candidate[2] or hashlib.sha256(path.read_bytes()).hexdigest()!=candidate[3]:
        raise ValueError("DIGEST")
    subprocess.Popen([str(Path(os.environ["SystemRoot"])/"System32"/"msiexec.exe"),"/i",str(path)])


def enabled(path,value=None):
    old=read(path)
    if value is not None:
        swap(path,old,b"yes" if value else b"no")
    return old==b"yes"
