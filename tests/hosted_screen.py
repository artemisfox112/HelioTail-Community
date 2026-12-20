"""Use only a disposable GitHub runner and a synthetic local WinForms field."""
import io
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

assert os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.environ.get("GITHUB_ACTIONS")=="true"
base=Path(sys.executable).parent
sys.path.insert(0,str(base/"engine"))
from PIL import Image
import desktop_tools as screen

child=subprocess.Popen(["powershell.exe","-NoProfile","-NonInteractive","-STA","-Command",r"""
Add-Type -AssemblyName System.Windows.Forms
$form=New-Object Windows.Forms.Form
$form.Text='LC synthetic window'
$form.ClientSize=New-Object Drawing.Size(480,320)
$form.BackColor=[Drawing.Color]::Teal
$box=New-Object Windows.Forms.TextBox
$box.Multiline=$true
$box.SetBounds(30,40,420,240)
$form.Controls.Add($box)
$form.Add_Shown({$form.Activate(); $box.Focus()})
$box.Add_TextChanged({if($box.Text -eq 'demo42'){$form.Text='LC verified'}})
[Windows.Forms.Application]::Run($form)
"""])
desk=screen.Desktop()
try:
    end=time.monotonic()+60
    while time.monotonic()<end:
        if child.poll() is not None:
            raise AssertionError(f"WinForms fixture exited before showing its window ({child.returncode})")
        found=[t for t in screen.list_local_windows() if t.title=='LC synthetic window' and t.pid==child.pid]
        if found:break
        time.sleep(.15)
    assert found,"WinForms fixture missing after 60s while process was running"
    target=found[0]
    time.sleep(.5)
    buf,_,size,exact=screen.capture_window(target,screen.rect(target.hwnd))
    assert exact and Image.open(io.BytesIO(buf)).convert("L").getextrema()[1]>150
    print("PASS window capture",size)
    if not screen.normal_desktop():
        print("::warning::Runner has no interactive desktop. Live input untested.")
    else:
        screen.activate_chosen(target)
        control=secrets.token_hex(16)
        desk.grant(target,control,lambda:child.poll() is None)
        end=time.monotonic()+5
        while desk.control_state()=="waiting" and time.monotonic()<end:
            time.sleep(.05)
        assert desk.control_state()=="active",desk.control_state()
        def run(name,**args):
            assert screen.foreground()==target.hwnd and screen.identity(target.hwnd).pid==child.pid
            return desk.perform_prepared(name,dict(control=control,**args),desk.prepare())
        shot=run("desktop_screenshot")
        x,y=shot.metadata["returned_size"]
        run("desktop_click",snapshot=shot.metadata["snapshot"],x=x//2,y=y//2)
        time.sleep(.25)
        assert desk.authorized(control)
        shot=run("desktop_screenshot")
        run("desktop_type",snapshot=shot.metadata["snapshot"],text="demo42")
        # WinForms processes the injected keystrokes asynchronously on hosted runners.
        deadline=time.monotonic()+5
        while True:
            current=screen.identity(target.hwnd)
            assert current.pid==child.pid
            if current.title=="LC verified":
                break
            if time.monotonic()>=deadline:
                raise AssertionError("Synthetic field did not receive demo42 within 5 seconds")
            time.sleep(.05)
        print("PASS session survived click and text entry")
finally:
    desk.clear()
    if child.poll() is None:child.terminate()
    child.wait(timeout=10)
