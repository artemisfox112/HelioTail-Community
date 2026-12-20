"""Local-only binary transfer prototype. No MCP registration or network access.

One explicitly owned transfer per context. Resume by exact offset within
that context, not after process restart. Existing workspace path checks
apply; this is not protection against a hostile concurrent local process.
"""
import hashlib
import os
import re
import secrets
import stat
from file_pages import fingerprint

MAX_BYTES=256*1024*1024
CHUNK=256*1024

def digest(data):
    return hashlib.sha256(data).hexdigest()

def check_hash(value):
    if type(value) is not str or not re.fullmatch("[0-9a-f]{64}",value):
        raise ValueError("BAD_SHA256")

def hash_file(f,size):
    f.seek(0)
    h=hashlib.sha256()
    left=size
    while left:
        data=f.read(min(CHUNK,left))
        if not data:raise ValueError("SIZE_CHANGED")
        h.update(data)
        left-=len(data)
    if f.read(1):raise ValueError("SIZE_CHANGED")
    return h.hexdigest()

def identity(st):
    return st.st_dev,st.st_ino

class Import:
    def __init__(self,w,path,size,sha256):
        check_hash(sha256)
        if type(size) is not int or not 0<=size<=MAX_BYTES:raise ValueError("TRANSFER_SIZE")
        self.w=w;self.path=path;self.size=size;self.sha256=sha256
        self.target=w.path(path)
        if self.target.exists() or not self.target.parent.is_dir():raise ValueError("DESTINATION_EXISTS_OR_PARENT_MISSING")
        self.tmp=self.target.with_name(".lc-transfer-"+secrets.token_hex(16)+".tmp")
        self.f=self.tmp.open("xb+")
        self.id=identity(os.fstat(self.f.fileno()))
        self.offset=0;self.closed=False;self.committed=False
        self.prefix=hashlib.sha256()
        self.last=None
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def status(self):
        return dict(offset=self.offset,size=self.size,committed=self.committed)
    def append(self,offset,data,sha256):
        if self.closed:raise ValueError("TRANSFER_CLOSED")
        check_hash(sha256)
        if type(offset) is not int or offset!=self.offset:raise ValueError("TRANSFER_OFFSET")
        if type(data) is not bytes or not 1<=len(data)<=CHUNK or self.offset+len(data)>self.size:
            raise ValueError("CHUNK_SIZE")
        if digest(data)!=sha256:raise ValueError("CHUNK_HASH")
        self._checked_stage()
        try:
            if self.f.write(data)!=len(data):raise OSError("SHORT_WRITE")
            self.f.flush()
        except OSError:
            self.close()
            raise
        self.prefix.update(data)
        self.last=(offset,len(data),sha256)
        self.offset+=len(data)
        return self.status()
    def retry(self,offset,data,sha256):
        # A reply may be lost after the write. Only acknowledge the exact last block.
        if self.closed or self.last!=(offset,len(data),sha256):return False
        if digest(data)!=sha256:raise ValueError("CHUNK_HASH")
        self._checked_stage()
        if os.fstat(self.f.fileno()).st_size!=self.offset:raise ValueError("STAGE_CHANGED")
        self.f.seek(offset)
        try:
            if self.f.read(len(data))!=data:raise ValueError("STAGE_CHANGED")
        finally:self.f.seek(self.offset)
        return True
    def _checked_stage(self):
        # Cleanup must not depend on the destination still being absent
        # or ordinary. Revalidate the parent and the exact owned stage.
        rel=str(self.target.parent.relative_to(self.w.root))
        if self.w.path(rel)!=self.target.parent:raise ValueError("DESTINATION_CHANGED")
        st=self.tmp.lstat()
        if (self.tmp.resolve()!=self.tmp or not stat.S_ISREG(st.st_mode) or st.st_nlink!=1
            or st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or identity(st)!=self.id):
            raise ValueError("STAGE_CHANGED")
    def commit(self,*,before_publish=None):
        if self.closed:raise ValueError("TRANSFER_CLOSED")
        if self.offset!=self.size:raise ValueError("INCOMPLETE_TRANSFER")
        self._checked_stage()
        self.f.flush()
        os.fsync(self.f.fileno())
        rev=fingerprint(self.f)
        if rev[1]!=self.size or hash_file(self.f,self.size)!=self.sha256 or fingerprint(self.f)!=rev:
            raise ValueError("TRANSFER_HASH")
        self.f.close()
        self.closed=True
        self._checked_stage()
        if self.w.path(self.path)!=self.target:raise ValueError("DESTINATION_CHANGED")
        if before_publish is not None and before_publish() is not True:
            raise ValueError("TRANSFER_AUTHORITY")
        # Windows rename never overwrites an existing destination.
        self.tmp.rename(self.target)
        self.committed=True
        return dict(bytes=self.size,sha256=self.sha256,committed=True)
    def close(self):
        if not self.closed:
            self.f.close()
            self.closed=True
        if not self.committed and self.tmp.exists():
            self._checked_stage()
            self.tmp.unlink()

class Export:
    def __init__(self,w,path):
        self.w=w;self.path=path
        self.sent=0
        self.f=w.path(path).open("rb")
        try:
            self.rev,self.size=fingerprint(self.f)
            if self.size>MAX_BYTES:raise ValueError("TRANSFER_SIZE")
            self.sha256=hash_file(self.f,self.size)
            self._check()
        except BaseException:
            self.f.close()
            raise
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def close(self):self.f.close()
    def _check(self):
        if fingerprint(self.f)!=(self.rev,self.size):raise ValueError("SOURCE_CHANGED")
        with self.w.path(self.path).open("rb") as current:
            if fingerprint(current)!=(self.rev,self.size):raise ValueError("SOURCE_CHANGED")
    def manifest(self):
        return dict(size=self.size,sha256=self.sha256)
    def read(self,offset,count=CHUNK):
        if self.f.closed:raise ValueError("TRANSFER_CLOSED")
        if type(offset) is not int or not 0<=offset<=self.size or type(count) is not int or not 1<=count<=CHUNK:
            raise ValueError("TRANSFER_RANGE")
        self._check()
        self.f.seek(offset)
        data=self.f.read(min(count,self.size-offset))
        self._check()
        if len(data)!=min(count,self.size-offset):raise ValueError("SOURCE_CHANGED")
        if offset<=self.sent:self.sent=max(self.sent,offset+len(data))
        return dict(offset=offset,data=data,sha256=digest(data),next_offset=offset+len(data),done=offset+len(data)==self.size)
