"""Synthetic multi-GiB Direct transfer across loopback, with a connection break."""
import concurrent.futures as cf
import socket
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import pro_tools as m

with tempfile.TemporaryDirectory() as tmp,cf.ThreadPoolExecutor(2) as pool:
    root=Path(tmp).resolve()
    for part in "AB":(root/part).mkdir()
    path=root/"A"/"sample.bin"
    size=2*1024**3+1234
    with path.open("wb") as stream:
        stream.write(b"start")
        stream.seek(size-3)
        stream.write(b"end")
    for run in range(2):
        a,b=[m.LanLink(community.Workspace(root/name)) for name in "AB"]
        a.online=b.online=True
        a.files.resume=b.files.resume=True
        a.sock,b.sock=socket.socketpair()
        a.sock.settimeout(30);b.sock.settimeout(30)
        b.routes.put(True)
        key=m.secrets.token_bytes(32)
        with socket.socket() as test:
            test.bind(("127.0.0.1",0));port=test.getsockname()[1]
        try:
            with patch.object(m,"public_endpoint",return_value=("127.0.0.1",port)):
                host=pool.submit(a.try_direct,True,"fixture",key)
                assert b.try_direct(False,"fixture",key) and host.result(30)
            for link in (a,b):
                link.sock.settimeout(125)
                link.sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
            with path.open("rb") as stream:a.files.offer.put((path.name,m.fingerprint(stream)))
            b.files.answers.put(True)
            for i in range(2100):
                receiver=pool.submit(b.files.receive,b.sock)
                a.files.send(a.sock)
                receiver.result(125)
                if run==0 and i==63:
                    stage=b.files.tmp
                    break
                if run and i==0:assert a.files.left==size-65*1024**2
                if a.files.out is None:break
            if run:
                dest=b.w.path(b.files.final)
                assert not stage.exists() and dest.stat().st_size==size
                with dest.open("rb") as stream:assert m.hashlib.file_digest(stream,"sha256").hexdigest()==a.files.digest
                print("DIRECT_RESUME_SHA256_OK",size)
        finally:
            for link in (a,b):
                link.close();link.files.close()
        if not run:assert stage.stat().st_size==64*1024**2
