from pathlib import Path
import tempfile
import hashlib
import unittest
import json
from unittest.mock import Mock,patch
import sys
import shutil
import os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community as c
import pro_tools as pro

class Collaboration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.owner=Mock()
        self.owner.review.return_value=True
        self.a=self.client("develop")
        self.b=self.client("edit")
        self.r=self.client("read")

    def client(self,profile,**kw):
        s=c.Local(self.root,profile,self.owner,**kw)
        self.addCleanup(s.close)
        return s

    def call(self,service,name,**kw):
        return json.loads(service.call(name,kw)[0]["text"])

    def test_roundtrip(self):
        post=self.call(self.a,"agent_post",kind="task",sender="A",recipient="B",message="prepare preview")
        self.assertFalse(self.call(self.r,"agent_inbox",recipient="C")["messages"])
        task=self.call(self.b,"agent_inbox",recipient="B")["messages"][0]
        self.assertEqual(task["id"],post["thread"])
        self.call(self.b,"agent_post",kind="status",sender="B",state="working",message="rendering",thread=task["thread"])
        (self.root/"out.blend").write_bytes(b"demo")
        self.call(self.b,"agent_post",kind="artifact",sender="B",state="done",artifact="out.blend",message="ready",thread=task["thread"])
        first=self.call(self.r,"agent_inbox",limit=1,thread=post["thread"])
        self.assertEqual(first["messages"][0]["file"]["sha256"],hashlib.sha256(b"demo").hexdigest())
        second=self.call(self.r,"agent_inbox",before=first["next_before"])
        self.assertEqual([x["kind"] for x in second["messages"]],["status","task"])
        (self.root/"out.blend").unlink()
        self.assertFalse(self.call(self.r,"agent_inbox",kind="artifact")["messages"][0]["file"]["available"])

    def test_scope_and_denial(self):
        for name in ("agent_post","media_preview","transfer_file","media_software"):
            self.assertNotIn(name,self.r.tools)
        self.owner.review.return_value=False
        with self.assertRaisesRegex(ValueError,"OWNER_DENIED"):
            self.call(self.a,"agent_post",kind="task",sender="a",message="x")
        self.assertFalse((self.root/pro.BOX).exists())
        self.owner.review.return_value=True
        with self.assertRaises(ValueError):
            self.call(self.a,"agent_post",kind="artifact",sender="a",message="x",artifact="../outside")
        self.assertNotIn("transfer_file",self.b.tools)
        self.assertNotIn("media_preview",self.b.tools)

    def test_invalid_messages(self):
        directory=self.root/pro.BOX
        directory.mkdir()
        for i,b in enumerate((b"null",b"[]" ,b"{}",b"a"*26000,b"invalid")):
            (directory/(f"{i:020d}-"+"0"*32+".json")).write_bytes(b)
        res=self.call(self.r,"agent_inbox")
        self.assertEqual((res["messages"],res["skipped"]),([],5))

    def test_copy_and_resume(self):
        data=os.urandom(4194304+4)
        (self.root/"one.bin").write_bytes(data)
        def interrupt(*args):raise InterruptedError()
        with self.assertRaises(InterruptedError):
            pro.local_copy(self.a.ws,"one.bin","two.bin",progress=interrupt)
        self.assertFalse((self.root/"two.bin").exists())
        with self.assertRaisesRegex(ValueError,"USE_RESUME"):
            self.call(self.a,"transfer_file",source="one.bin",destination="two.bin")
        result=self.call(self.a,"transfer_file",source="one.bin",destination="two.bin",resume=True)
        self.assertEqual(result["resumed_bytes"],4194304)
        self.assertEqual((self.root/"two.bin").read_bytes(),data)
        with self.assertRaises(ValueError):self.call(self.a,"transfer_file",source="one.bin",destination="two.bin")
        with self.assertRaises(ValueError):self.call(self.a,"transfer_file",source="one.bin",destination="../bad")

    def test_asset_search(self):
        d=self.root/"scene"/"assets"
        d.mkdir(parents=True)
        (d/"Ship.blend").write_bytes(b"")
        (d/".git").write_text("gitdir: ../outside")
        items=self.call(self.r,"workspace_scan")["matches"]
        self.assertEqual(set(i["kind"] for i in items),{"asset","folder","gitfile"})
        self.assertEqual(self.call(self.r,"workspace_scan",query="ship")["matches"][0]["path"],"scene/assets/Ship.blend")
        self.assertTrue(self.call(self.r,"workspace_scan",limit=1)["partial"])
        with self.assertRaises(ValueError):self.call(self.r,"workspace_scan",path="../")
        s=self.client("edit",group=True)
        self.assertEqual(self.call(s,"project_find",assets="ship")["projects"],["scene"])
        self.assertEqual(self.call(s,"project_find",assets="missing")["projects"],[])
        self.call(s,"agent_post",project="scene",kind="question",sender="a",message="progress?")
        self.assertFalse(self.call(self.r,"agent_inbox")["messages"])
        self.assertEqual(len(self.call(s,"agent_inbox",project="scene")["messages"]),1)

    def test_diagnostics(self):
        self.call(self.a,"system_info")
        for event in [("command","failed:2"),("agent_post","OWNER_DENIED"),("workspace_scan","BAD_CALL"),("controller","MONITOR_ERROR")]:
            self.a.execution.audit(*event)
        d=self.call(self.a,"system_info",diagnostics=True)["diagnostics"]["recent_events"]
        for key in ("program_nonzero","owner_denied","tool_rejected","internal_error"):
            self.assertGreaterEqual(d[key],1)
    def test_preview_limits(self):
        (self.root/"a.mp4").write_bytes(b"")
        with patch.object(pro,"decoder_path",return_value=None):
            with self.assertRaisesRegex(ValueError,"FFMPEG_NOT_CONFIGURED"):
                self.call(self.a,"media_preview",source="a.mp4",destination="out.jpg",times_ms=[0])
        for dest,times in [("../out.jpg",[0]),("out.cmd",[1]),("out.jpg",[]),("out.jpg",[-1]),("out.jpg",[1]*13)]:
            with self.assertRaises(ValueError):
                self.call(self.a,"media_preview",source="a.mp4",destination=dest,times_ms=times)

class ConnectTests(unittest.TestCase):
    def test_internet_exchange(self):
        import pro_tools as lc
        from workspace import Workspace
        from unittest.mock import patch
        import threading,time,socket
        from contextlib import ExitStack
        room,key=lc.secrets.token_bytes(16),lc.secrets.token_bytes(32)
        ticket=lc.internet_ticket(room,key)
        self.assertEqual(lc.internet_parse(ticket),(room,key))
        for bad in (ticket[:-1],ticket+"A",ticket.replace("HT4-","HT1-")):
            with self.assertRaises(ValueError):lc.internet_parse(bad)
        with ExitStack() as stack:
            tmp=Path(stack.enter_context(tempfile.TemporaryDirectory()))
            def link(name):
                p=tmp/name;p.mkdir()
                return lc.LanLink(Workspace(p.resolve()))
            a,b=link("a"),link("b")
            pending={}
            class Relay:
                def __init__(self,r,host):
                    if host:pending[r]=socket.socketpair()
                    self.raw=pending[r][int(host)]
                def start(self,owner):pass
                def bridge(self,s):
                    def pump(src,dst):
                        try:
                            while chunk:=src.recv(65536):dst.sendall(chunk)
                        except OSError:pass
                        finally:
                            for end in (src,dst):
                                try:end.shutdown(socket.SHUT_RDWR)
                                except OSError:pass
                    up=threading.Thread(target=pump,args=(s,self.raw),daemon=True);up.start()
                    pump(self.raw,s);up.join(2);self.raw.close();s.close()
            stack.enter_context(patch.object(lc,"RelaySocket",Relay))
            def run(peer,code=""):
                t=threading.Thread(target=peer.run,args=("Internet",code),daemon=True);t.start()
                stack.callback(t.join,4);stack.callback(peer.close)
            def event(link,key):
                kind,value=link.events.get(timeout=8)
                self.assertEqual(kind,key,value)
                return value
            run(a)
            code=event(a,"invite")
            self.assertEqual(list(pending),[lc.internet_parse(code)[0]])
            run(b,code)
            event(a,"confirm");a.approve.set()
            event(a,"connected");event(b,"connected")
            self.assertEqual(a.pair_key,b.pair_key)
            self.assertNotEqual(a.pair_key,lc.internet_parse(code)[1])
            self.assertEqual(a.files.MAX,128*1024**2)
            self.assertEqual(a.sock.version(),"TLSv1.3")
            sent=a.w.perform("agent_post",dict(sender="dev",kind="question",message="test",connect_session=a.sid))
            self.assertEqual(sent["delivery"],"queued_for_internet")
            for _ in range(120):
                if b.received and a.sent:break
                time.sleep(.05)
            msg=b.w.perform("agent_inbox",{})["messages"][0]
            self.assertTrue(msg["via_internet"])
            self.assertNotIn("connect_session",msg)
            self.assertEqual(msg["thread"],sent["thread"])
            self.assertEqual(a.sent,1)
            self.assertEqual(a.w.perform("agent_inbox",{})["messages"][0]["delivery"],"delivered")
            frame=dict(id=sent["id"],post={k:msg[k] for k in ("kind","sender","recipient","thread","message","state") if k in msg},ack="",file=False)
            self.assertEqual(b.accept_frame(frame),sent["id"])
            self.assertEqual(len(b.w.perform("agent_inbox",{})["messages"]),1)

            import os
            stack.enter_context(patch.dict(os.environ,{"LOCALAPPDATA":str(tmp)}))
            c,d=link("c"),link("d")
            for l in (c,d):lc.remember_pair(l.w,a.pair_key)
            c.paired=True
            run(c)
            invite=event(c,"invite")
            self.assertEqual(len(lc.paired_room(invite)),16)
            run(d,invite)
            event(c,"confirm");c.approve.set()
            event(c,"connected");event(d,"connected")
            self.assertEqual(d.pair_key,a.pair_key)
            self.assertTrue(c.paired and d.paired)

    def test_project_pair(self):
        import pro_tools as lc
        from workspace import Workspace
        from unittest.mock import patch
        import os
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"LOCALAPPDATA":d}):
            root=Path(d).resolve()
            for name in "AB":(root/name).mkdir()
            a,b=[Workspace(root/k) for k in "AB"]
            key=lc.secrets.token_bytes(32)
            lc.remember_pair(a,key)
            self.assertEqual(lc.saved_pair(a),key)
            self.assertNotIn(key,lc.pair_file(a).read_bytes())
            with self.assertRaises(FileExistsError):lc.remember_pair(a,key)
            lc.pair_file(b).write_bytes(lc.pair_file(a).read_bytes())
            with self.assertRaises(ValueError):lc.saved_pair(b)
            lc.pair_file(a).unlink()
            with self.assertRaises(FileNotFoundError):lc.saved_pair(a)

    def test_direct_and_fallback(self):
        import pro_tools as lc
        import socket,concurrent.futures as cf
        from unittest.mock import patch
        for bad in ["127.0.0.1:5000","10.0.0.1:4567","[::1]:5432","example.org:5555","169.254.1.1:5555","1.1.1.1:80"]:
            with self.assertRaises(ValueError):lc.public_endpoint(bad)
        self.assertEqual(lc.public_endpoint("1.1.1.1:5555"),("1.1.1.1",5555))
        with socket.socket() as test:
            test.bind(("127.0.0.1",0));port=test.getsockname()[1]
        for success in [True,False]:
            a,b=lc.LanLink(None),lc.LanLink(None)
            a.sock,b.sock=socket.socketpair()
            for link in (a,b):
                link.sock.settimeout(8)
                link.routes.put(True);link.routes.put(True)
            key=lc.secrets.token_bytes(32)
            try:
                with patch.object(lc,"public_endpoint",return_value=("127.0.0.1",port)),cf.ThreadPoolExecutor(2) as pool:
                    with patch.object(lc,"direct_socket",side_effect=lc.direct_socket if success else TimeoutError()):
                        h=pool.submit(a.try_direct,True,"fixture",key)
                        self.assertEqual(b.try_direct(False,"fixture",key),success)
                        self.assertEqual(h.result(14),success)
                        if success:self.assertEqual(a.sock.version(),"TLSv1.3")
                        lc.lan_send(a.sock,{"ok":True})
                        self.assertEqual(lc.lan_receive(b.sock),{"ok":True})
            finally:a.close();b.close()

    def test_crossed_file_offers(self):
        """A simultaneous incoming offer must not change the outgoing digest."""
        import concurrent.futures as cf
        import socket
        from workspace import Workspace
        for accept in (False,True):
            with self.subTest(accept=accept),tempfile.TemporaryDirectory() as d,cf.ThreadPoolExecutor(1) as pool:
                root=Path(d).resolve()
                for name in "AB":(root/name).mkdir()
                a,b=[pro.LanLink(Workspace(root/name)) for name in "AB"]
                a.sock,b.sock=socket.socketpair()
                def turn(src,dst):
                    received=pool.submit(dst.files.receive,dst.sock)
                    src.files.send(src.sock)
                    received.result(5)
                try:
                    first,second=b"a"*9301,b"b"*8403
                    for link,data in ((a,first),(b,second)):
                        link.online=True
                        link.files.resume=True
                        link.files.BLOCK=4096
                        link.sock.settimeout(4)
                        p=link.w.root/"same-name.bin"
                        p.write_bytes(data)
                        with p.open("rb") as f:link.files.offer.put((p.name,pro.fingerprint(f)))
                    # Both offers are pending before either owner decides.
                    turn(a,b)
                    turn(b,a)
                    self.assertIsNotNone(a.files.pending)
                    self.assertIsNotNone(b.files.pending)
                    a.files.answers.put(accept)
                    b.files.answers.put(True)
                    for _ in range(3):
                        turn(a,b)
                        if b.files.out:turn(b,a)
                    self.assertEqual(b.w.path(b.files.final).read_bytes(),first)
                    if accept:
                        self.assertEqual(a.w.path(a.files.final).read_bytes(),second)
                    else:
                        self.assertIsNone(a.files.tmp)
                        self.assertFalse((a.w.root/pro.BOX/"Received").exists())
                    for link in (a,b):
                        self.assertIsNone(link.files.pending)
                        self.assertIsNone(link.files.out)
                finally:
                    for link in (a,b):
                        link.close()
                        link.files.close()

    def test_partial_file(self):
        import pro_tools as lc
        from workspace import Workspace
        import socket,concurrent.futures as cf
        with tempfile.TemporaryDirectory() as d,cf.ThreadPoolExecutor(2) as pool:
            root=Path(d).resolve()
            for k in "AB":(root/k).mkdir()
            p=root/"A"/"sample.bin"
            data=bytes(range(256))*600
            p.write_bytes(data)
            for phase in range(3):
                a,b=[lc.LanLink(Workspace(root/k)) for k in "AB"]
                a.sock,b.sock=socket.socketpair()
                for l in (a,b):
                    l.online=True;l.files.resume=True;l.files.BLOCK=65536;l.sock.settimeout(4)
                with p.open("rb") as f:a.files.offer.put((p.name,lc.fingerprint(f)))
                b.files.answers.put(True)
                def turn():
                    t=pool.submit(b.files.receive,b.sock)
                    a.files.send(a.sock)
                    t.result(5)
                try:
                    if phase==1:
                        stage.write_bytes(b"x"*65536)
                        with self.assertRaisesRegex(ValueError,"PREFIX_MISMATCH"):turn()
                    else:
                        if phase==2:stage.write_bytes(data[:65536])
                        turn()
                        if phase==0:stage=b.files.tmp
                        if phase==2:
                            self.assertEqual(a.files.left,len(data)-131072)
                            turn()
                            self.assertEqual(b.w.path(b.files.final).read_bytes(),data)
                            self.assertFalse(stage.exists())
                finally:
                    for l in (a,b):l.close();l.files.close()
                if phase==0:self.assertEqual(stage.read_bytes(),data[:65536])

    def test_delivery_order(self):
        import pro_tools as lc
        from workspace import Workspace
        from unittest.mock import patch
        import os
        with tempfile.TemporaryDirectory() as d:
            w=Workspace(Path(d).resolve())
            link=lc.LanLink(w)
            w.path(lc.BOX,True)
            w.path(lc.BOX+"/Connect.active").write_text(link.sid)
            folder=w.path(lc.BOX+"/send-"+link.sid,True)
            thread="3"*32
            for pct,state,mid in [(35,"working","f"*32),(100,"done","0"*32)]:
                with patch.object(lc.secrets,"token_hex",side_effect=[mid,mid]):
                    lc.post_message(w,dict(kind="status",sender="agent",thread=thread,connect_session=link.sid,
                                           state=state,progress=pct,message="Test"))
            msgs=lc.center_snapshot(w)[0]
            self.assertEqual([x["delivery"] for x in msgs],["queued","queued"])
            for expected in ["f"*32,"0"*32]:
                with os.scandir(folder) as it:name=lc.queue_head(it)
                self.assertEqual(name[-37:-5],expected)
                link.receipt(folder/name)
            self.assertEqual([x["delivery"] for x in lc.center_snapshot(w)[0]],["delivered","delivered"])

    def test_agent_center(self):
        import pro_tools as lc
        from workspace import Workspace
        with tempfile.TemporaryDirectory() as d:
            w=Workspace(Path(d).resolve())
            t=lc.center_post(w,"task","Prepare report","artist",state="open")
            self.assertEqual(t["delivery"],"saved_to_project")
            with self.assertRaises(ValueError):lc.center_post(w,"answer","text",session="a"*32)
            with self.assertRaises(ValueError):lc.center_post(w,"task","text","bad sender")
            def update(**kw):
                return w.perform("agent_post",dict(sender="artist",kind="status",thread=t["thread"],message="Render",**kw))
            update(state="working",progress=45)
            data,skip,partial,tail=lc.center_snapshot(w)
            self.assertFalse(skip or partial or tail)
            rows,agents=lc.center_threads(data)
            self.assertEqual(agents,["artist"])
            self.assertEqual((len(rows),rows[0]["percent"],rows[0]["owner"]),(1,45,"artist"))
            self.assertEqual(lc.center_threads(data,rows[0]["last"]+301_000_000_000)[1],[])
            with self.assertRaises(ValueError):update(progress=101)
            update(state="blocked")
            self.assertIsNone(lc.center_threads(lc.center_snapshot(w)[0])[0][0]["percent"])
            (w.root/"final.txt").write_bytes(b"done")
            w.perform("agent_post",dict(sender="artist",kind="artifact",artifact="final.txt",message="report",thread=t["thread"],state="done"))
            rows,_=lc.center_threads(lc.center_snapshot(w)[0])
            self.assertEqual((rows[0]["state"],len(rows[0]["results"])),("done",1))
            self.assertTrue(rows[0]["results"][0]["file"]["available"])
            folder=w.path(lc.BOX+"/Received",True)
            for ext in (".bin",".part",".exe"):(folder/("a"*24+ext)).write_bytes(b"dummy")
            self.assertEqual([x[1] for x in lc.center_files(w)],["a"*24+".bin"])
            for i in range(52):lc.center_post(w,"task",str(i))
            self.assertTrue(lc.center_snapshot(w,50)[3])
            self.assertEqual(len(lc.center_snapshot(w)[0]),56)

    def test_lost_reply(self):
        import pro_tools as lc
        from unittest.mock import Mock
        r=lc.RelaySocket(bytes(16),True)
        r.owner=Mock(stop=lc.threading.Event(),events=lc.queue.Queue(),direct=False)
        r.slow=True
        c1,c2=Mock(),Mock()
        c1.getresponse.side_effect=ConnectionResetError()
        res=c2.getresponse.return_value
        res.status=200
        res.length=0
        res.read.return_value=b""
        res.getheader.side_effect={"X-Ack":"1","X-Index":"0"}.get
        partial=Mock()
        partial.getresponse.return_value.status=200
        partial.getresponse.return_value.length=12
        partial.getresponse.return_value.read.return_value=b"short"
        r.connect=Mock(side_effect=[c1,partial,c2])
        self.assertEqual(r.request("sync",b"data"),(1,b""))
        self.assertEqual(c1.request.call_args,partial.request.call_args)
        self.assertEqual(c1.request.call_args,c2.request.call_args)
        self.assertEqual([r.owner.events.get_nowait()[0] for _ in range(2)],["retry","restored"])
        r.close()
    def test_ticket(self):
        import pro_tools as lc
        k=lc.secrets.token_bytes(32)
        self.assertEqual(lc.lan_parse(lc.lan_ticket("192.168.1.9",55555,k)),(("192.168.1.9",55555),k))
        for bad in ["127.0.0.1","0.0.0.0","8.8.8.8","169.254.1.1","::1","224.0.0.1"]:
            with self.assertRaises(ValueError):lc.lan_ip(bad)
        for obj in [dict(artifact="secret"),dict(connect_session="a"*32),dict(project="x"),dict(kind="artifact"),dict(command="echo")]:
            with self.assertRaises(ValueError):lc.lan_validate(dict({"sender":"a","message":"demo","thread":"b"*32,"kind":"task"},**obj))

    def test_connect(self):
        import pro_tools as lc
        import threading,time
        from workspace import Workspace
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp,patch.object(lc,"lan_ip",side_effect=lambda a:"127.0.0.1" if a=="127.0.0.1" else self.fail("external address")):
            def client(name):
                p=Path(tmp)/name;p.mkdir()
                return lc.LanLink(Workspace(p.resolve()))
            a,b,c=map(client,["a","b","wrong"])
            threads=[]
            def run(peer,ticket=""):
                t=threading.Thread(target=peer.run,args=("127.0.0.1",ticket),daemon=True)
                threads.append(t);t.start()
            def event(link,expected):
                kind,value=link.events.get(timeout=8)
                self.assertEqual(kind,expected,value)
                return value
            def wait_for(fn):
                end=time.monotonic()+6
                while time.monotonic()<end:
                    if fn():return
                    time.sleep(.04)
                self.fail("timeout")
            try:
                run(a)
                code=event(a,"invite")
                run(c,lc.lan_ticket(*lc.lan_parse(code)[0],b"x"*32))
                event(c,"error");event(c,"closed")
                run(b,code);event(a,"confirm")
                self.assertIsNone(lc.lan_session(a.w))
                a.approve.set()
                event(a,"connected");event(b,"connected")
                self.assertEqual(b.sock.version(),"TLSv1.3")
                def inbox(link):return link.w.perform("agent_inbox",{})
                def send(link,**kw):return link.w.perform("agent_post",dict(sender="dev",message="test",kind="question",**kw))
                send(a)
                task=send(a,connect_session=inbox(a)["connect_session"])
                self.assertEqual(task["delivery"],"queued_for_lan")
                wait_for(lambda:a.sent==1)
                m=inbox(b)["messages"]
                self.assertEqual(len(m),1)
                self.assertTrue(m[0]["via_lan"])
                send(b,thread=m[0]["thread"],connect_session=b.sid)
                wait_for(lambda:b.sent==1)
                self.assertEqual(inbox(a)["messages"][0]["thread"],task["thread"])
                self.assertEqual(a.received,1)
                with self.assertRaises(ValueError):send(a,connect_session=a.sid,artifact="private.txt")
                data=b"abcd"*345678
                (a.w.root/"sample.mp4").write_bytes(data)
                with (a.w.root/"sample.mp4").open("rb") as f:a.files.offer.put(("sample.mp4",lc.fingerprint(f)))
                self.assertEqual(event(b,"file"),("sample.mp4",len(data)))
                b.files.answers.put(True)
                saved=event(b,"saved")
                event(a,"sent")
                self.assertEqual(b.w.path(saved).read_bytes(),data)
                with b.w.path(saved).open("rb") as f:b.files.offer.put((saved,lc.fingerprint(f)))
                event(a,"file")
                a.files.answers.put(False)
                event(b,"declined")
                self.assertFalse((a.w.root/"HelioTail-Exchange"/"Received").exists())
                b.close()
                event(b,"closed")
                wait_for(lambda:a.stop.is_set())
                wait_for(lambda:lc.lan_session(a.w) is None)
                with self.assertRaises(ValueError):send(a,connect_session=a.sid)
            finally:
                for link in (a,b,c):link.close()
                for t in threads:t.join(4)
