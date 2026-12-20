"""Experimental worker source consistency check, not a hostile-local-user boundary."""
import hashlib
import stat
from pathlib import Path

PINS = {'winhost.py': '2af1afbbeaa6c4753e4a351bd1bbe7f54549169e25a0fec4384e0a578fc5dbd2', 'protocol_worker_fixture.py': 'f781e630a6e541b39c4886c26e925392666f93f18aa2586debb5097cf7b6ac42', 'conpty_fixture.py': '6be35d0d22c4400f9b2d85aae603b821b43faf7e297fccbfcef72cb24b3fca36', 'pty_protocol.py': 'e1c95c6d334cce948789d18dba4f205b028d67de2e4597b561786271f5753aff', 'pty_launch.py': '961bb28e07afaba704d438fed22d2c2d13ec6d5a5ec47f9536038dcb287a7281'}

def verify_worker_sources(root):
    root=Path(root).absolute()
    if root.resolve()!=root:raise ValueError("WORKER_SOURCE_INTEGRITY")
    for name,expected in PINS.items():
        p=root/name
        try:
            before=p.stat(follow_symlinks=False)
            if (not stat.S_ISREG(before.st_mode) or
                before.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                before.st_nlink!=1 or before.st_size>256*1024):
                raise ValueError("WORKER_SOURCE_INTEGRITY")
            with p.open("rb") as f:data=f.read(256*1024+1)
            after=p.stat(follow_symlinks=False)
            if (before.st_size!=len(data) or
                (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns) or
                hashlib.sha256(data).hexdigest()!=expected):
                raise ValueError("WORKER_SOURCE_INTEGRITY")
        except OSError:
            raise ValueError("WORKER_SOURCE_INTEGRITY") from None
