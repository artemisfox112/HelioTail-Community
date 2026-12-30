"""HelioTail aggregate-only HTTPS receiver. Python 3.10+, no third-party modules."""
import datetime as dt
import json
import os
import socket
import sqlite3
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FLAGS = frozenset("first day week month d7 d30 teams connect codex gemini claude_code claude_desktop".split())
VERSION = "1.0.0-beta.18.1"
UPSERT = ("INSERT INTO totals(day,version,metric,total) VALUES(?,?,?,?) "
          "ON CONFLICT(day,version,metric) DO UPDATE SET total=total+excluded.total")


def parse(raw):
    try:
        obj = json.loads(raw.decode("ascii"))
        if type(obj) is not dict or list(obj) != ["version","day","metric","count"]:
            return
        if json.dumps(obj, separators=(",",":")).encode("ascii") != raw:
            return
        version, date, kind, n = obj.values()
        if version != VERSION or type(n) is not int or type(kind) is not str:
            return
        day = dt.date.fromisoformat(date)
        age = (dt.datetime.now(dt.timezone.utc).date()-day).days
        if date != day.isoformat() or not 0 <= age <= 7:
            return
        if (kind in FLAGS and n == 1) or (kind in ("commands","errors") and age and 1 <= n <= 10000):
            return date, version, kind, n
    except (ValueError,TypeError,RecursionError):
        return


def receive(conn):
    data = b""
    deadline = time.monotonic()+3
    while b"\r\n\r\n" not in data:
        if len(data) >= 2048 or time.monotonic() > deadline:
            return
        chunk = conn.recv(2048-len(data))
        if not chunk:
            return
        data += chunk
    head, body = data.split(b"\r\n\r\n",1)
    lines = head.split(b"\r\n")
    if lines[0] != b"POST /v1/count HTTP/1.1":
        return
    headers = {}
    for line in lines[1:]:
        key, sep, val = line.partition(b":")
        key = key.lower()
        if not sep or key not in (b"host",b"content-length",b"content-type",b"accept-encoding",b"connection",b"user-agent",b"accept") or key in headers:
            return
        headers[key] = val.strip()
    size = headers.get(b"content-length",b"")
    if not headers.get(b"host") or not size.isdigit() or len(size)>3 or int(size)>160 or headers.get(b"content-type")!=b"application/json":
        return
    while len(body)<int(size):
        if time.monotonic() > deadline:
            return
        chunk = conn.recv(int(size)-len(body))
        if not chunk:
            return
        body += chunk
    if len(body)==int(size):
        return parse(body)


def main():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.num_tickets = 0
    context.options |= ssl.OP_NO_TICKET
    context.load_cert_chain(Path(__file__).with_name("server.pem"), Path(os.environ["CREDENTIALS_DIRECTORY"])/"key")
    db = sqlite3.connect(Path(os.environ["STATE_DIRECTORY"])/"counts.sqlite",check_same_thread=False)
    db.execute("PRAGMA max_page_count=4096")
    db.executescript(Path(__file__).with_name("schema.sql").read_text())
    lock = threading.Lock()
    slots = threading.BoundedSemaphore(8)

    def serve(raw):
        try:
            with raw, context.wrap_socket(raw, server_side=True) as conn:
                row = receive(conn)
                status = b"400 Bad Request"
                if row:
                    with lock, db:
                        db.execute(UPSERT,row)
                    status = b"204 No Content"
                conn.sendall(b"HTTP/1.1 "+status+b"\r\nConnection: close\r\nContent-Length: 0\r\nCache-Control: no-store\r\n\r\n")
        except (OSError,ValueError,sqlite3.Error):
            pass
        finally:
            slots.release()

    with socket.socket() as sock, ThreadPoolExecutor(8) as pool:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(("127.0.0.1",9443))
        sock.listen(32)
        # One shared limit. No peer key, cookie or client address table.
        tokens, last = 24, time.monotonic()
        while True:
            slots.acquire()
            raw = sock.accept()[0]
            now = time.monotonic()
            tokens = min(24,tokens+12*(now-last))
            last = now
            if tokens<1:
                raw.close()
                slots.release()
                time.sleep(.025)
                continue
            tokens -= 1
            raw.settimeout(3)
            pool.submit(serve,raw)


if __name__ == "__main__":
    main()
