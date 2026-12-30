"""Receiver contract, source-only. No network connections or disk state."""
import datetime as dt
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from receiver import parse, receive, VERSION


class Incoming:
    def __init__(self,data):
        self.data=data

    def recv(self,n):
        n=min(n,7)
        data,self.data=self.data[:n],self.data[n:]
        return data


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime.now(dt.timezone.utc).date()
        self.row=dict(version=VERSION,day=self.now.isoformat(),metric="day",count=1)

    def body(self,**changes):
        return json.dumps({**self.row,**changes},separators=(",",":")).encode()

    def test_strict(self):
        self.assertIsNotNone(parse(self.body()))
        for change in (dict(ip="192.0.2.111"),dict(account="private"),dict(metric="private"),
                       dict(count=True),dict(count=2),dict(day="2026-02-31"),dict(version="other"),
                       dict(day=str(self.now-dt.timedelta(days=8))),dict(metric="errors")):
            self.assertIsNone(parse(self.body(**change)))
        yesterday=str(self.now-dt.timedelta(days=1))
        self.assertIsNotNone(parse(self.body(day=yesterday,metric="commands",count=10000)))
        self.assertIsNone(parse(self.body(day=yesterday,metric="commands",count=10001)))

    def test_http(self):
        body=self.body()
        head=b"POST /v1/count HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: "+str(len(body)).encode()+b"\r\n"
        for extra in (b"Cookie: private",b"X-Forwarded-For: 192.0.2.111",b"Transfer-Encoding: chunked",b"Content-Length: 1"):
            self.assertIsNone(receive(Incoming(head+extra+b"\r\n\r\n"+body)))
        self.assertEqual(receive(Incoming(head+b"\r\n"+body)),(str(self.now),VERSION,"day",1))
        self.assertIsNone(receive(Incoming(head+b"\r\n"+body[:-1])))
        self.assertIsNone(receive(Incoming(head.replace(b"count ",b"count?q=test ")+b"\r\n"+body)))
