"""Exercise the actual Tk buttons in hidden test windows. No desktop control."""
from pathlib import Path
import gc
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
qa=Path(tempfile.gettempdir())
import tkinter as tk
from unittest.mock import patch
import configure,controls,clients,time
controls.enable_dpi()
real=tk.Tk


def test_setup():
 with tempfile.TemporaryDirectory() as temp:
  home=Path(temp)
  paths=clients.locations(home,home)
  for p in paths.values():
   p.parent.mkdir()
  r=real()
  r.withdraw()
  app=configure.Setup(r,"en",paths)
  def click(key):
   app.buttons[key].invoke()
   r.update_idletasks()
  for locale in ("en","ru"):
   app.lang=locale
   app.draw()
   click("connect")
   window=r._lan_window
   window.withdraw()
   assert window.title()=="HelioTail Connect · LAN / Internet" and not getattr(r,"_lan_link",None)
   import pro_tools as pro
   from workspace import Workspace
   project=home/("agent-center-"+locale);project.mkdir()
   work=Workspace(project)
   t=pro.center_post(work,"task","demo","dev",state="open")
   pro.post_message(work,dict(sender="dev",thread=t["thread"],message="Rendering",progress=65,kind="status",state="working"))
   center=pro.show_center(r,locale,str(project))
   center.withdraw()
   end=time.monotonic()+6
   while not center._center["rows"] and time.monotonic()<end:r.update();time.sleep(.03)
   assert center._center["rows"][0]["percent"]==65
   listing,detail,combo,query=center._center_widgets
   assert "65%" in listing.get("1.0","end")
   for index in (0,1,2,3):center._center_drill(index);r.update()
   query.set("absent");assert not center._center["selected"]
   query.set("");combo.current(0);combo.event_generate("<<ComboboxSelected>>");r.update()
   assert "demo" in detail.get("1.0","end")
   center.destroy()
   print("CENTER_UI_OK",locale)
   window.destroy()
  app.lang="en";app.draw()
  def check(key,ask=False):
   errors.append(key)
   return False
  with patch.object(app,"alert",return_value=True):
   click("catalog")
   assert app.compact
   click("scope")
   assert app.group and not app.compact and "catalog" not in app.buttons
   click("scope")
   assert not app.group
  errors=[]
  app.alert=check
  with patch.object(configure.filedialog,"askdirectory",return_value=str(home)):
   click("primary")
   assert app.folder==str(home)
  for lang in ("en","ru"):
   assert app.lang==lang
   import management
   with patch.object(management,"BASE",home),patch.object(management,"data_file",return_value=home/"monitor.sqlite"),patch.object(management,"Vault",return_value=management.Vault(home)):
    assert "processes" in app.buttons
    manager=management.Manager(app,r,"tasks")
    def insert(k):
     with manager.db:
      manager.db.execute("INSERT INTO live VALUES(?,?,?,?,0)",(k,int(time.time()),"Demo",""))
      manager.db.execute("INSERT INTO process_info VALUES(?,?,?,?)",(k,"preview",90,5))
    insert("a")
    insert("b")
    manager.show("tasks")
    manager.view.selection_set(("a","b"))
    r.update()
    assert len(manager.view.selection())==2
    with patch.object(management.messagebox,"askyesno",return_value=False):
     manager.stop_selected.invoke()
    assert not manager.db.execute("SELECT SUM(stop) FROM live").fetchone()[0]
    def approve(*args,**kw):
     insert("later")
     return True
    with patch.object(management.messagebox,"askyesno",side_effect=approve):
     manager.stop_all.invoke()
    assert set(manager.db.execute("SELECT token FROM live WHERE stop=1"))=={("a",),("b",)}
    with manager.db:manager.db.execute("DELETE FROM live")
    for mode in ("tasks","vault","trash","update","journal"):
     manager.show(mode)
     r.update_idletasks()
    manager.close()
    print("MANAGEMENT_UI_OK",lang,flush=True)
   click("help")
   click("primary")
   for p in configure.PROFILES:
    click("access")
    click(p)
    assert app.profile==p
   click("access")
   click("read")
   click("catalog")
   assert app.compact
   click("chatgpt")
   click("primary")
   until=time.monotonic()+18
   while app.busy and time.monotonic()<until:
    r.update()
    time.sleep(.02)
   assert app.panel and not app.panel.conn and not errors
   app.panel.close()
   for client,path in paths.items():
    if client=="cursor":click("more")
    click(client)
    click("primary")
    until=time.monotonic()+18
    while app.busy and time.monotonic()<until:
     r.update()
     time.sleep(.02)
    assert not errors and app.page=="done" and path.exists(),(errors,app.page)
    click("undo")
    assert not path.exists()
   click("more")
   click("other")
   with patch.object(r,"clipboard_clear") as clear,patch.object(r,"clipboard_append") as put:
    click("primary")
    until=time.monotonic()+18
    while app.busy and time.monotonic()<until:
     r.update()
     time.sleep(.02)
    assert app.page=="done" and clear.called and clients.KEY in put.call_args.args[0]
   click("help")
   print("CONFIG_UI_OK",lang,flush=True)
   click("lang")
  r.destroy()


def test_reopen():
 from saved_connection import Settings
 import chatgpt_link
 with tempfile.TemporaryDirectory() as temp:
  home=Path(temp)
  (home/"Alpha").mkdir()
  store=Settings(home)
  store.save(str(home),"full","ru",True,"tunnel_example","synthetic-value")
  paths=clients.locations(home,home)
  fake=__import__('unittest.mock',fromlist=['Mock']).Mock()
  fake.job.done.is_set.return_value=False
  fake.ready.return_value=True
  r=real()
  r.withdraw()
  with patch.object(chatgpt_link,"Connection",return_value=fake) as connect:
   app=configure.Setup(r,"en",paths,store)
   until=time.monotonic()+18
   while app.busy and time.monotonic()<until:
    r.update()
    time.sleep(.02)
   assert app.panel and app.panel.conn is fake and app.group and app.profile=="full"
   assert app.lang=="ru" and app.panel.inputs[1].get()==""
   assert "--all-projects" in connect.call_args.args[0]["args"]
   app.panel.forget()
   assert store.load() is None
   fake.close.assert_called_once()
   app.panel.close()
   app.close()
 print("RESTORE_UI_OK",flush=True)


with patch.object(configure.messagebox,"askyesno",return_value=False),patch.object(configure.messagebox,"showerror",return_value=None),patch.object(configure.messagebox,"showwarning",return_value=None):
 test_reopen()
 test_setup()
gc.collect()
class Hidden(real):
 def __init__(self,*a,**k):
  super().__init__(*a,**k)
  self.withdraw()
 def deiconify(self):pass
 def mainloop(self,*a):
  def reject():
   children=self.winfo_children()
   for child in children:
    for button in child.winfo_children():
     if isinstance(button,tk.Button) and button['text'] in ['Deny','Отклонить']:
      button.invoke()
      return
   self.after(30,reject)
  self.after(90,reject)
  self.after(2500,self.quit)
  super().mainloop(*a)
with patch.object(tk,"Tk",Hidden):

 gc.collect()
 for lang in ['en','ru']:
  o=controls.Owner(lang,qa,'desktop')
  try:
   assert not o.review("desktop_request",{"reason":"test"})
   assert not o.active()
   assert o.thread.is_alive()
   print('DENY_UI_OK',lang)
  finally:o.close()
