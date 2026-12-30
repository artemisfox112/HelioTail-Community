"""Only render windows containing synthetic counters."""
from pathlib import Path
import sys,time,tempfile,ctypes
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import controls
controls.enable_dpi()
from PIL import ImageGrab
import tkinter as tk
import privacy_view,usage_stats
out=Path(sys.argv[1])
def walk(parent):
    for w in parent.winfo_children():
        yield w
        yield from walk(w)
with patch.object(usage_stats,"_schedule"), tempfile.TemporaryDirectory() as d,patch.object(usage_stats,"_path",return_value=Path(d)/'state.db'):
    for dpi in [0,96,120,144]:
        for lang in ['ru','en']:
            t=tk.Tk()
            t.geometry("2x2+5+5")
            if dpi:t.tk.call("tk","scaling",dpi/72)
            t.update()
            for enabled in (False,True):
                usage_stats.choose(enabled)
                usage_stats.provider("Gemini")
                w=privacy_view.show(SimpleNamespace(lang=lang),t)
                w.geometry("+40+30")
                w.update()
                time.sleep(.12)
                w.update()
                widgets=list(walk(w))
                buttons=[b for b in widgets if isinstance(b,tk.Button)]
                assert len(buttons)==2
                assert w.winfo_height()<=controls.work_area(t)[1]-36,(dpi,lang,w.winfo_height())
                for b in widgets:
                    if isinstance(b,(tk.Label,tk.Button)):
                        assert b.winfo_ismapped() and b.winfo_width()>=b.winfo_reqwidth()-1 and b.winfo_height()>=b.winfo_reqheight()-1,(b.cget("text"),b.winfo_geometry())
                hwnd=ctypes.windll.user32.GetParent(w.winfo_id())
                img=ImageGrab.grab(window=hwnd)
                img.save(out/f"privacy-{lang}-{dpi}-{int(enabled)}.png")
                print(dpi,lang,enabled,img.size,t.winfo_fpixels('1i'),flush=True)
                buttons[int(not enabled)].invoke()
                assert usage_stats.status()==("off" if enabled else "on")
            t.destroy()
