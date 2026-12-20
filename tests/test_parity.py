from pathlib import Path
import tempfile
import hashlib
import unittest
import json
from unittest.mock import Mock,patch
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community as c
from credential_vault import Vault
import project_recycle
import updates


class Integration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.root=self.base/"Тест папка"
        self.root.mkdir()
        self.owner=Mock()
        self.owner.active.return_value=False
        self.owner.review.return_value=True
        self.s=c.Local(self.root,"develop",self.owner)
        self.addCleanup(lambda:self.s.close())
        self.s.ws.vault=Vault(self.base)

    def call(self,name,**args):
        return json.loads(self.s.call(name,args)[0]["text"])

    def test_process_snapshot_stop(self):
        from management import request_stops
        from execution import process_kind
        for command,kind in [("npm run dev","preview"),("blender -b","blender"),("ffmpeg -i","media"),
                             ("npm run build","build"),("pytest","test")]:
            self.assertEqual(process_kind(dict(command=command)),kind)
        def start():
            return self.call("start_process",shell="powershell",command="Start-Sleep 40 # vite private-value",wait_ms=100)["session"]
        first,second=start(),start()
        e=self.s.execution
        with e.results_lock:
            e.collect()
            with e.db_lock:
                ids=[r[0] for r in e.db.execute("SELECT token FROM live")]
                self.assertEqual(set(ids),{first,second})
                self.assertEqual(e.db.execute("SELECT DISTINCT kind FROM process_info").fetchall(),[("preview",)])
                self.assertNotIn("private-value",str(list(e.db.iterdump())))
                self.assertEqual(request_stops(e.db,[first]),1)
        self.assertTrue(self.s.ws.sessions[first].done.wait(8))
        self.assertFalse(self.s.ws.sessions[second].done.is_set())
        late=start()
        with e.db_lock:self.assertEqual(request_stops(e.db,ids),1)
        self.assertTrue(self.s.ws.sessions[second].done.wait(8))
        self.assertFalse(self.s.ws.sessions[late].done.is_set())
        with e.results_lock:
            e.collect()
            with e.db_lock:
                self.assertEqual(e.db.execute("SELECT token FROM process_info").fetchall(),[(late,)])
                request_stops(e.db,[late])
        self.assertTrue(self.s.ws.sessions[late].done.wait(8))

    def test_new_package_name(self):
        tag="v1.0.0-beta.7"
        name="HelioTail-Community-1.0.0-beta.7-x64-ru.msi"
        asset=dict(name=name,browser_download_url=updates.BASE+tag+"/"+name,digest="sha256:"+"a"*64,size=42)
        self.assertEqual(updates.select([dict(tag_name=tag,assets=[asset])],"1.0.0-beta.6","ru")[2],name)

    def test_idle_cursor_cleanup(self):
        import search_pages as sp
        (self.root/"a.txt").write_text("needle\n"*100)
        self.call("search_files",query="needle",mode="content",paged=True)
        state=self.s.ws._paged_search
        self.assertFalse(state.closed)
        state.last-=sp.TTL+1
        until=time.monotonic()+4
        while not state.closed and time.monotonic()<until:
            time.sleep(.05)
        self.assertTrue(state.closed)
        self.assertFalse(state.stack)

    def test_batch(self):
        reply=self.call("start_command_batch",commands=["echo one","echo two"],wait_ms=3500)
        self.assertIn("two",reply["output"])
        self.assertEqual(reply["exit_code"],0)

    def test_clients(self):
        from task_runner import Receipts
        first=Receipts(self.base/"receipts.sqlite")
        second=Receipts(self.base/"receipts.sqlite")
        self.addCleanup(second.close)
        first.reserve(self.root,"8"*32,{"steps":[]})
        self.assertEqual(second.read(self.root)[0]["state"],"reserved")
        first.close()
        self.assertEqual(second.read(self.root)[0]["state"],"unknown")

    def test_scan(self):
        r=self.call("start_process",shell="cmd",command="echo unique-string",wait_ms=3500)
        data=self.call("read_output",session=r["session"],plain_tail=True)
        self.assertIn("unique-string",str(data["transcript"]))
        data=self.call("read_output",session=r["session"],contains="unique-string")
        self.assertEqual(data["scan"]["matched"],1)

    def test_window(self):
        self.s.tools=c.catalog("desktop")
        target=object()
        self.owner.review.return_value=target
        with patch.object(self.s.ws.desktop,"grant") as grant:
            result=self.call("desktop_request",reason="test",application="example.exe")
            self.assertEqual(result["scope"],"window")
            self.assertIs(grant.call_args.args[0],target)

    def test_repeat(self):
        marker="b"*32
        with patch.object(c,"data_file",return_value=self.base/"local.sqlite"):
            self.s.persistent=True
            self.call("start_process",shell="cmd",command="echo first",operation_id=marker,wait_ms=3500)
            self.s.close()
            self.s=c.Local(self.root,"develop",self.owner,persistent=True)
            result=self.call("list_processes",operation_id=marker)
            self.assertEqual(result["operations"][0]["state"],"completed")
            with self.assertRaisesRegex(ValueError,"OPERATION_ALREADY_RESERVED"):
                self.call("start_process",shell="cmd",command="echo duplicate",operation_id=marker)

    def test_plan(self):
        marker="a"*32
        steps=[dict(shell="cmd",command=cmd,cwd=".") for cmd in ("echo 1","exit /b 3","echo not-run")]
        self.assertTrue(self.call("start_command_batch",steps=steps,operation_id=marker)["accepted"])
        until=time.monotonic()+14
        while self.s.execution.tasks.busy() and time.monotonic()<until:time.sleep(.07)
        row=self.call("list_processes",operation_id=marker)["operations"][0]
        self.assertEqual(row["state"],"failed",row)
        self.assertEqual(len(row["steps"]),2)
        self.assertEqual(row["steps"][-1]["exit_code"],3)

    def test_cancel(self):
        reply=self.call("start_process",shell="powershell",command="Start-Sleep -Seconds 30",wait_ms=30)
        token=reply["session"]
        engine=self.s.execution
        with engine.db_lock,engine.db:
            engine.db.execute("UPDATE live SET stop=1 WHERE token=?",(token,))
        self.assertTrue(self.s.ws.sessions[token].done.wait(10))
        self.assertNotIn("Start-Sleep",str(list(engine.db.execute("SELECT * FROM events"))))

    def test_conpty(self):
        launch=self.call("start_process",shell="cmd",terminal_mode="conpty",
            command="set /p answer=READY & echo FINISHED",wait_ms=1200)
        key=launch["session"]
        resized=self.call("send_input",session=key,text="",resize={"cols":96,"rows":30})
        self.assertEqual(resized["requested_size"]["cols"],96)
        self.call("send_input",session=key,text="OK\r")
        self.assertTrue(self.s.ws.sessions[key].done.wait(14))
        page=self.call("read_output",session=key,cursor=0)
        self.assertIn("FINISHED",page["output"])
        self.assertEqual(page["exit_code"],0)

    def test_recycle(self):
        f=self.root/"file.txt"
        f.write_bytes(b"sample")
        trash=self.call("recycle_file",path=f.name,sha256=hashlib.sha256(b"sample").hexdigest())
        self.assertFalse(f.exists())
        f.write_bytes(b"new")
        with self.assertRaises(ValueError):project_recycle.restore(self.s.ws,trash["trash_id"])
        self.assertEqual(f.read_bytes(),b"new")
        f.unlink()
        project_recycle.restore(self.s.ws,trash["trash_id"])
        self.assertEqual(f.read_bytes(),b"sample")
        folder=self.root/"folder"
        folder.mkdir()
        f.rename(folder/"example.txt")
        row=self.call("recycle_directory",path="folder")
        project_recycle.restore(self.s.ws,row["trash_id"])
        self.assertEqual((folder/"example.txt").read_bytes(),b"sample")

    def test_credentials(self):
        secret="fake-value-1234"
        v=self.s.ws.vault
        v.save("demo","GitHub",secret)
        self.assertNotIn(secret,str(self.call("credential_list")))
        self.owner.review.return_value=False
        with patch.object(v,"_request") as http:
            with self.assertRaisesRegex(ValueError,"OWNER_DENIED"):
                self.call("credential_check",alias="demo")
            http.assert_not_called()
        self.owner.active.return_value=True
        with self.assertRaisesRegex(ValueError,"END_CONTROL_FIRST"):
            self.call("credential_list")
        v.delete("demo")
        self.assertFalse(v.metadata())

    def test_catalog(self):
        self.assertEqual(self.call("project_catalog")["projects"][0]["name"],self.root.name)
        self.s.tools=c.catalog("desktop")
        self.assertEqual(self.call("desktop_request_status")["state"],"idle")

    def test_updates(self):
        name="LocalCommander-Community-1.0.0-beta.1-x64-en.msi"
        url=updates.BASE+"v1.0.0-beta.1/"+name
        asset=dict(name=name,browser_download_url=url,digest="sha256:"+hashlib.sha256(b"test").hexdigest(),size=4)
        rel=[dict(tag_name="v1.0.0-beta.1",prerelease=True,assets=[asset])]
        previous="1.0.0-alpha.6"
        self.assertIsNone(updates.select(rel,"1.0.0-beta.1","en"))
        self.assertIsNone(updates.select(rel,"1.0.0-beta.2","en"))
        value=updates.select(rel,previous,"en")
        self.assertIsNotNone(value)
        self.assertIsNone(updates.select(rel,"1.0.0","en"))
        with patch.object(updates,"fetch",return_value=b"fail"):
            with self.assertRaisesRegex(ValueError,"DIGEST"):updates.download(value,self.base)
        with patch.object(updates,"fetch",return_value=b"test"):
            self.assertEqual(updates.download(value,self.base).read_bytes(),b"test")
        asset["browser_download_url"]="https://example.invalid/"+name
        self.assertIsNone(updates.select(rel,previous,"en"))
