"""Bounded UTF-8 byte pages; metadata revision is not a content hash."""
import codecs
import hashlib
import os
import stat
import ctypes as c
from ctypes import wintypes as w
import msvcrt

MAX_PAGE=65536

class FileInfo(c.Structure):
    _fields_ = [("attributes",w.DWORD),("created",w.FILETIME),
                ("accessed",w.FILETIME),("modified",w.FILETIME),
                ("volume",w.DWORD),("size_high",w.DWORD),("size_low",w.DWORD),
                ("links",w.DWORD),("id_high",w.DWORD),("id_low",w.DWORD)]

_get_info=c.WinDLL("kernel32",use_last_error=True).GetFileInformationByHandle
_get_info.argtypes=[w.HANDLE,c.POINTER(FileInfo)]
_get_info.restype=w.BOOL

def fingerprint(file):
    info=FileInfo()
    if not _get_info(msvcrt.get_osfhandle(file.fileno()),c.byref(info)):
        raise c.WinError(c.get_last_error())
    if info.links!=1 or info.attributes & (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_DIRECTORY):
        raise ValueError("LINK_OR_SPECIAL_FILE")
    size=(info.size_high<<32)|info.size_low
    fields=(info.volume,info.id_high,info.id_low,size,
            info.modified.dwHighDateTime,info.modified.dwLowDateTime,
            info.created.dwHighDateTime,info.created.dwLowDateTime)
    return hashlib.sha256(repr(fields).encode("ascii")).hexdigest(),size

def read_page(workspace,path,args):
    start=args["byte_offset"]
    expected=args.get("expected_revision")
    if start and expected is None:
        raise ValueError("PAGE_REVISION_REQUIRED")
    count=args.get("byte_count",MAX_PAGE)
    if not 4<=count<=MAX_PAGE:
        raise ValueError("BAD_PAGE_SIZE")
    target=workspace.path(path)
    with target.open("rb") as f:
        revision,size=fingerprint(f)
        if expected is not None and expected!=revision:
            raise ValueError("STALE_PAGE")
        if start>size:
            raise ValueError("BAD_CURSOR")
        f.seek(start)
        data=f.read(min(count,size-start))
        if b"\0" in data:
            raise ValueError("BINARY_PAGE")
        final=start+len(data)==size
        decoder=codecs.getincrementaldecoder("utf-8")("strict")
        try:
            text=decoder.decode(data,final=final)
        except UnicodeDecodeError:
            raise ValueError("INVALID_UTF8_PAGE") from None
        consumed=len(data)-len(decoder.getstate()[0])
        if fingerprint(f)!=(revision,size):
            raise ValueError("STALE_PAGE")
        with workspace.path(path).open("rb") as current:
            if fingerprint(current)!=(revision,size):
                raise ValueError("STALE_PAGE")
        if len(data)!=min(count,size-start):
            raise ValueError("STALE_PAGE")
    end=start+consumed
    return dict(text=text,byte_offset=start,bytes_read=consumed,total_bytes=size,
                next_byte_offset=end if end<size else None,
                page_revision=revision,revision_kind="metadata_not_content_hash")
