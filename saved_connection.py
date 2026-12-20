"""Per-user Windows DPAPI. No commands, grants or active control handles on disk."""
import ctypes as c
import json
import os
from pathlib import Path
from clients import read,swap


class Blob(c.Structure):
    _fields_=[("size",c.c_uint32),("ptr",c.c_void_p)]


def protect(data,decode=False):
    buf=c.create_string_buffer(data)
    source=Blob(len(data),c.cast(buf,c.c_void_p))
    result=Blob()
    crypt=c.WinDLL("crypt32",use_last_error=True)
    fn=crypt.CryptUnprotectData if decode else crypt.CryptProtectData
    fn.argtypes=[c.POINTER(Blob),c.c_void_p,c.c_void_p,c.c_void_p,c.c_void_p,c.c_uint32,c.POINTER(Blob)]
    if not fn(c.byref(source),None,None,None,None,1,c.byref(result)):
        raise c.WinError(c.get_last_error())
    try:
        return c.string_at(result.ptr,result.size)
    finally:
        c.memset(result.ptr,0,result.size)
        c.windll.kernel32.LocalFree(c.c_void_p(result.ptr))


class Settings:
    def __init__(self,parent=None):
        self.path=Path(parent or os.environ["LOCALAPPDATA"])/"LocalCommanderCommunity"/"connection.dpapi"

    def save(self,folder,profile,lang,group,tid,key,selection=None,compact=False):
        row=dict(folder=folder,profile=profile,lang=lang,group=group,tid=tid,key=key)
        if compact:row["catalog"]="compact"
        if selection:row["selection"]=selection
        data=protect(json.dumps(row,ensure_ascii=False).encode())
        swap(self.path,read(self.path),data)

    def load(self):
        data=read(self.path)
        if data is None:
            return None
        row=json.loads(protect(data,True))
        if (type(row) is not dict or row.get("catalog","standard") not in ("standard","compact") or set(row)-{"selection","catalog"}!={"folder","profile","lang","group","tid","key"}
            or type(row["group"]) is not bool or any(type(v) is not str for k,v in row.items() if k!="group")
            or row["lang"] not in ("en","ru")):
            raise ValueError("BAD_SETTINGS")
        return row

    def forget(self):
        current=read(self.path)
        if current is not None:
            swap(self.path,current,None)
