"""User-local credential vault. Secrets are never returned by MCP tools."""
import ctypes as C
from ctypes import wintypes as W
import json
import hashlib
import os
from pathlib import Path
import re
import secrets
import stat
import urllib.request
import urllib.error
import ssl
import threading
class Blob(C.Structure):
    _fields_=[("size",W.DWORD),("data",C.c_void_p)]

BASE=Path(os.environ["LOCALAPPDATA"])/"LocalCommanderCommunity"

PROVIDERS={
    "GitHub":("https://api.github.com/user","Bearer "),
    "OpenAI":("https://api.openai.com/v1/models","Bearer "),
    "Render":("https://api.render.com/v1/owners?limit=1","Bearer "),
    "Cloudflare":("https://api.cloudflare.com/client/v4/user/tokens/verify","Bearer "),
    "Netlify":("https://api.netlify.com/api/v1/user","Bearer "),
}
ALIAS=re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}")
MAX_ENTRIES=64
crypt=C.WinDLL("crypt32",use_last_error=True)
kernel=C.WinDLL("kernel32",use_last_error=True)
crypt.CryptProtectData.argtypes=[C.POINTER(Blob),W.LPCWSTR,C.POINTER(Blob),W.LPVOID,W.LPVOID,W.DWORD,C.POINTER(Blob)]
crypt.CryptProtectData.restype=W.BOOL
crypt.CryptUnprotectData.argtypes=[C.POINTER(Blob),W.LPVOID,C.POINTER(Blob),W.LPVOID,W.LPVOID,W.DWORD,C.POINTER(Blob)]
crypt.CryptUnprotectData.restype=W.BOOL
kernel.LocalFree.argtypes=[W.HLOCAL]
kernel.LocalFree.restype=W.HLOCAL
def dpapi(data,decrypt=False):
    if not 0<len(data)<=131072:raise ValueError("CREDENTIAL_SIZE")
    buf=C.create_string_buffer(data)
    source,result=Blob(len(data),C.addressof(buf)),Blob()
    try:
        if decrypt:
            ok=crypt.CryptUnprotectData(C.byref(source),None,None,None,None,1,C.byref(result))
        else:
            ok=crypt.CryptProtectData(C.byref(source),"LocalCommander credential",None,None,None,1,C.byref(result))
        if not ok:raise OSError("WINDOWS_PROTECTION_FAILED")
        return C.string_at(result.data,result.size)
    finally:
        C.memset(buf,0,len(buf))
        if result.data:
            C.memset(result.data,0,result.size)
            kernel.LocalFree(result.data)

def ordinary(path):
    m=path.lstat()
    return not (m.st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT) and stat.S_ISREG(m.st_mode) and m.st_nlink==1

class Vault:
    def __init__(self,base=BASE):
        self.base=Path(base)
        self.directory=self.base/"credentials"
        self.lock=threading.RLock()
    def _check(self,create=False):
        if self.base.resolve()!=self.base.absolute() or not self.base.is_dir():
            raise ValueError("VAULT_BASE")
        if create:
            self.directory.mkdir(exist_ok=True)
        if not self.directory.exists():return False
        if not self.directory.is_dir() or self.directory.resolve()!=self.directory.absolute() or self.directory.lstat().st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("VAULT_PATH")
        return True
    def _path(self,alias):
        if type(alias) is not str or not ALIAS.fullmatch(alias) or os.path.isreserved(alias):
            raise ValueError("BAD_CREDENTIAL_ALIAS")
        return self.directory/(alias.lower()+".dpapi")
    def _snapshot(self,path):
        if not ordinary(path):raise ValueError("INVALID_CREDENTIAL_RECORD")
        with path.open("rb") as f:
            data=f.read(131073)
        if len(data)>131072:raise ValueError("INVALID_CREDENTIAL_RECORD")
        obj=json.loads(dpapi(data,True).decode("utf-8"))
        if not isinstance(obj,dict) or set(obj)!={"alias","provider","secret"} or self._path(obj["alias"])!=path or obj["provider"] not in PROVIDERS or not isinstance(obj["secret"],str):
            raise ValueError("INVALID_CREDENTIAL_RECORD")
        if not 8<=len(obj["secret"])<=4096 or any(not 33<=ord(ch)<=126 for ch in obj["secret"]):
            raise ValueError("INVALID_CREDENTIAL_RECORD")
        return obj,(obj["provider"],hashlib.sha256(data).hexdigest())
    def _read(self,path):
        return self._snapshot(path)[0]
    def save(self,alias,provider,secret):
        with self.lock:
            self._check(True)
            path=self._path(alias)
            if provider not in PROVIDERS or type(secret) is not str or not 8<=len(secret)<=4096 or not secret.isascii() or any(not 33<=ord(ch)<=126 for ch in secret):
                raise ValueError("INVALID_CREDENTIAL")
            if path.exists():
                if not ordinary(path):raise ValueError("INVALID_CREDENTIAL_RECORD")
            elif len(list(self.directory.glob("*.dpapi")))>=MAX_ENTRIES:
                raise ValueError("VAULT_FULL")
            raw=json.dumps(dict(alias=alias,provider=provider,secret=secret),ensure_ascii=True).encode()
            encrypted=dpapi(raw)
            tmp=self.directory/("new-"+secrets.token_hex(12)+".tmp")
            try:
                with tmp.open("xb") as f:
                    f.write(encrypted);f.flush();os.fsync(f.fileno())
                if path.exists() and not ordinary(path):raise ValueError("INVALID_CREDENTIAL_RECORD")
                os.replace(tmp,path)
            finally:tmp.unlink(missing_ok=True)
    def metadata(self):
        with self.lock:
            if not self._check():return []
            rows=[]
            for path in sorted(self.directory.glob("*.dpapi"))[:MAX_ENTRIES]:
                try:
                    record=self._read(path)
                    rows.append(dict(alias=record["alias"],provider=record["provider"],available=True))
                except (OSError,ValueError,TypeError):
                    rows.append(dict(alias=path.stem,provider="unknown",available=False))
            return rows
    def delete(self,alias):
        with self.lock:
            if not self._check():return
            path=self._path(alias)
            if path.exists():
                if not ordinary(path):raise ValueError("INVALID_CREDENTIAL_RECORD")
                path.unlink()
    def prepare(self,alias):
        with self.lock:
            if not self._check():raise ValueError("CREDENTIAL_NOT_FOUND")
            path=self._path(alias)
            return self._snapshot(path)[1]

    def _record_for(self,alias,prepared):
        with self.lock:
            if not self._check():raise ValueError("CREDENTIAL_NOT_FOUND")
            path=self._path(alias)
            if not path.exists():raise ValueError("CREDENTIAL_NOT_FOUND")
            record,identity=self._snapshot(path)
            if prepared is not None and identity!=prepared:
                raise ValueError("CREDENTIAL_CHANGED")
            return record
    def check(self,alias,prepared=None):
        record=self._record_for(alias,prepared)
        url,_=PROVIDERS[record["provider"]]
        return self._request(record,url,"check")
    def query(self,alias,operation,resource="",prepared=None):
        record=self._record_for(alias,prepared)
        provider=record["provider"]
        if operation=="github_repo" and provider=="GitHub":
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}",resource) or resource.split("/")[1] in (".",".."):
                raise ValueError("BAD_REPOSITORY")
            url="https://api.github.com/repos/"+resource
        elif operation=="render_service" and provider=="Render":
            if not re.fullmatch(r"srv-[A-Za-z0-9]{5,64}",resource):
                raise ValueError("BAD_SERVICE_ID")
            url="https://api.render.com/v1/services/"+resource
        elif operation=="openai_models" and provider=="OpenAI" and not resource:
            url="https://api.openai.com/v1/models"
        else:raise ValueError("CREDENTIAL_OPERATION_MISMATCH")
        return self._request(record,url,operation)
    def _request(self,record,url,operation):
        # The operation chooses the host and response projection; never accept arbitrary URLs.
        secret=record["secret"]
        prefix=PROVIDERS[record["provider"]][1]
        request=urllib.request.Request(url,method="GET",headers={"Authorization":prefix+secret,"User-Agent":"LocalCommander-CredentialBroker/1.5","Accept":"application/json"})
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        result=dict(alias=record["alias"],provider=record["provider"])
        try:
            with opener.open(request,timeout=8) as response:
                status=response.status
                result.update(http_status=status,accepted=200<=status<300)
                if operation=="check" and record["provider"]!="Cloudflare":
                    return result
                data=response.read(262145)
                if len(data)>262144:raise ValueError("RESPONSE_LIMIT")
                obj=json.loads(data)
                if operation=="check":
                    result["accepted"]=obj.get("success") is True and obj.get("result",{}).get("status")=="active"
                elif operation=="github_repo":
                    result["repository"]=project(obj,("full_name","private","default_branch","archived","updated_at"),secret)
                elif operation=="render_service":
                    result["service"]=project(obj,("id","name","type","suspended","updatedAt"),secret)
                else:
                    models=obj.get("data",[])
                    if not isinstance(models,list):raise ValueError("RESPONSE_FORMAT")
                    result["models"]=[project(m,("id",),secret) for m in models[:100]]
                    result["truncated"]=len(models)>100
                return result
        except urllib.error.HTTPError as e:
            status=e.code;e.close()
            return dict(result,http_status=status,accepted=False)
        except (OSError,ValueError,TypeError,AttributeError):
            return dict(result,accepted=False,error="NETWORK_OR_RESPONSE_ERROR")

def project(obj,fields,secret):
    if not isinstance(obj,dict):raise ValueError("RESPONSE_FORMAT")
    result={}
    for field in fields:
        val=obj.get(field)
        if isinstance(val,str):result[field]=val.replace(secret,"[redacted]")[:512]
        elif type(val) in (int,bool):result[field]=val
        elif val is None:result[field]=None
    return result

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

NAMES=frozenset({"credential_list","credential_check","credential_query"})
def register(tool,string):
    tool("credential_list","List locally stored credential aliases and provider names only. Requires individual local approval; never returns any secret.")
    tool("credential_check","Check one saved credential against its fixed provider HTTPS endpoint, return only verification status. Requires individual local approval; never returns any secret.","alias",alias=string(48,pattern="^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$"))
    tool("credential_query","Use a named local credential for a fixed read-only provider query: GitHub repository metadata, Render service metadata, or OpenAI model IDs. No raw secrets or arbitrary requests. Individual local approval.","alias operation",alias=string(48,pattern="^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$"),operation=string(20,enum=["github_repo","render_service","openai_models"]),resource=string(150))
def perform(w,name,args):
    v=w.vault
    if name=="credential_list":return dict(credentials=v.metadata())
    if name=="credential_query":return v.query(args["alias"],args["operation"],args.get("resource",""))
    return v.check(args["alias"])
