"""Disposable live relay test. Never log invitations or user data."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tempfile,threading,os,json,time
import community,pro_tools as m

with tempfile.TemporaryDirectory() as tmp:
 def make(name):
  p=Path(tmp)/name;p.mkdir()
  return m.LanLink(community.Workspace(p))
 a,b=make("A"),make("B")
 def run(l,ticket=""):
  t=threading.Thread(target=l.run,args=("Internet",ticket),daemon=True);t.start();return t
 def expect(l,k):
  deadline=time.monotonic()+900
  while True:
   ev,v=l.events.get(timeout=max(.1,deadline-time.monotonic()))
   if ev not in ("retry","restored"):break
   print(ev,flush=True)
  assert ev==k,(ev,v if ev=='error' else '')
  print(k,round(time.monotonic(),1),flush=True);return v
 try:
  ha=run(a)
  code=expect(a,"invite")
  hb=run(b,code)
  expect(a,"confirm");a.approve.set()
  expect(a,"connected");expect(b,"connected")
  def send(l,**kw):return l.w.perform("agent_post",dict(sender="test",connect_session=l.sid,message="synthetic",**kw))
  t=send(a,kind="question")
  for i in range(1400):
   if b.received:break
   time.sleep(.1)
  assert b.w.perform("agent_inbox",{})["messages"][0]["thread"]==t["thread"]
  send(b,kind="answer",thread=t["thread"])
  for i in range(5):send(a,kind="status",thread=t["thread"],progress=(i+1)*20,state="working" if i<4 else "done")
  for _ in range(2000):
   if a.sent>=6 and b.sent:break
   time.sleep(.1)
  print(a.sent,b.sent,b.received,a.received,flush=True)
  assert (a.sent,b.sent,b.received,a.received)==(6,1,6,1)
  assert all(r["delivery"]=="delivered" for r in a.w.perform("agent_inbox",{})["messages"] if "connect_session" in r)
  rows,_=m.center_threads(m.center_snapshot(b.w)[0])
  assert rows[0]["state"]=="done"
  assert [msg["message"] for msg in rows[0]["events"] if msg["kind"]=="status"]==[f"[{i*20}%] synthetic" for i in range(1,6)]
  print("receipts verified, Agent Center order OK",flush=True)
  # Both offers must be open before either side accepts. This used to
  # overwrite the outgoing digest with the incoming one.
  forward=os.urandom(262145)
  backward=os.urandom(1048832)
  for link,content in ((a,forward),(b,backward)):
   p=link.w.root/"sample.bin";p.write_bytes(content)
   with p.open("rb") as f:link.files.offer.put((p.name,m.fingerprint(f)))
  expect(a,"file");expect(b,"file")
  a.files.answers.put(True);b.files.answers.put(True)
  # Host sends first and finishes first because its file is shorter.
  expect(a,"sent");at_b=expect(b,"saved")
  at_a=expect(a,"saved");expect(b,"sent")
  assert a.w.path(at_a).read_bytes()==backward and b.w.path(at_b).read_bytes()==forward
  assert (a.sent,b.sent,b.received,a.received)==(6,1,6,1)
  print("TLS",a.sock.version(),"file bytes",len(backward),"reverse",len(forward),flush=True)
 finally:
  a.close();b.close();time.sleep(.6)
