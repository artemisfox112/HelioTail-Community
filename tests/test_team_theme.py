"""Palette, local bindings and live status updates without a desktop session."""
from pathlib import Path
import sys
import tkinter as tk
import unittest
from unittest.mock import Mock,patch
from tkinter import ttk

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"engine")]
import team_theme as theme


def contrast(a,b):
    def luminance(rgb):
        values=[int(rgb[i:i+2],16)/255 for i in (1,3,5)]
        return sum(weight*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
                   for v,weight in zip(values,(.2126,.7152,.0722)))
    dark,light=sorted((luminance(a),luminance(b)))
    return (light+.05)/(dark+.05)


def widget(cls,parent=None,**source):
    """Use real Misc.configure/config/[] dispatch, replacing only the Tcl end."""
    w=cls.__new__(cls)
    w.master=parent
    w.children={}
    if parent is not None:
        parent.children[id(w)]=w
    w.bind=Mock()
    w.options=source
    w.keys=source.keys
    w.cget=source.__getitem__
    w._configure=lambda cmd,cnf,kw: source.update(cnf or {},**kw)
    return w


class ThemeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(theme,"dark_frames"))
        self.team=widget(tk.Toplevel,background="#100f20")
        self.theme=theme.Theme(self.team)

    def test_isolated_dialog_and_live_status_roundtrip(self):
        other=widget(tk.Toplevel,background="#100f20")
        sibling=theme.Theme(other)
        self.assertFalse(self.theme.light)
        self.theme.toggle()
        dialog=widget(tk.Toplevel,self.team,background="#10101e")
        status=widget(tk.Label,dialog,background="#1d1932",foreground="#64e6c6")
        self.theme.attach(dialog)
        self.theme.attach(dialog)
        dialog.bind.assert_called_once()
        self.assertEqual(self.team.cget("background"),theme.BG)
        self.assertEqual(status.cget("foreground"),theme.MINT)
        status.configure(fg="#ffce88",text="Paused")
        self.assertEqual(status.cget("foreground"),theme.WARN)
        status["foreground"]="#ffb5ad"
        self.assertEqual(status.cget("foreground"),theme.ERROR)
        self.assertFalse(sibling.light)
        self.assertEqual(other.cget("background"),"#100f20")
        self.theme.toggle()
        self.assertEqual(status.options,dict(background="#1d1932",foreground="#ffb5ad",text="Paused"))
        self.assertEqual(dialog.cget("background"),"#10101e")
        self.assertNotIn("configure",vars(status))
        self.assertNotIn("config",vars(status))

    def test_late_widget_and_multiple_toggles_keep_originals(self):
        self.theme.toggle()
        w=widget(tk.Button,self.team,background="#353050",foreground="white")
        callback=self.team.bind.call_args.args[1]
        callback(Mock(widget=w))
        self.assertEqual(w.cget("background"),theme.SOFT)
        w.config(bg="#6448d7")
        for _ in range(3):
            self.theme.toggle()
            self.assertEqual(w.options,dict(background="#6448d7",foreground="white"))
            self.theme.toggle()
            self.assertEqual(w.cget("foreground"),theme.PANEL)

    def test_contrast_of_statuses_and_actions(self):
        for fg in set(theme.TEXT.values())|{theme.INK,theme.ACCENT}:
            for bg in (theme.BG,theme.PANEL):
                self.assertGreaterEqual(contrast(fg,bg),4.5,(fg,bg))
        for bg in (*theme.PRIMARY,"#353050"):
            colors=theme._colors(widget(tk.Button),dict(background=bg,foreground="white",
                                  activebackground=bg,activeforeground="white",disabledforeground="#aaa5bb"))
            for state in ("","active","disabled"):
                self.assertGreaterEqual(contrast(colors[state+"foreground"],
                    colors.get(state+"background",colors["background"])),4.5,(bg,state))

    def test_scoped_treeview_and_diff_tags(self):
        table=widget(ttk.Treeview,self.team,style="Monitor.Treeview")
        table._w=".table"
        table.tk=Mock()
        table.tk.splitlist.return_value=("busy",)
        table.tag_configure=Mock(side_effect=lambda tag,key=None,**kw:"#65e3c2" if key=="foreground" else "")
        preview=widget(tk.Text,self.team,background="#161428")
        preview.tag_names=Mock(return_value=("sel","remove"))
        preview.tag_cget=Mock(side_effect=lambda tag,key:"#ffb5ad" if key=="foreground" else "#3a2032")
        preview.tag_configure=Mock()
        with patch.object(ttk,"Style") as style:
            self.theme.toggle()
            self.assertEqual(table.cget("style"),"HTLight.Monitor.Treeview")
            for entry in style.return_value.configure.call_args_list:
                self.assertTrue(entry.args[0].startswith("HTLight."))
            table.tag_configure.assert_called_with("busy",foreground=theme.MINT)
            preview.tag_configure.assert_called_once_with("remove",foreground=theme.ERROR,background="#ffe6e9")
            self.theme.toggle()
            self.assertEqual(table.cget("style"),"Monitor.Treeview")
            table.tag_configure.assert_called_with("busy",foreground="#65e3c2")
            preview.tag_configure.assert_called_with("remove",foreground="#ffb5ad",background="#3a2032")
