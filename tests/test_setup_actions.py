"""Local setup shortcuts. No client, tunnel, credentials or provider requests."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import configure
import setup_view


class SetupActions(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.project=self.root/"Project"
        self.project.mkdir()
        self.app=a=configure.Setup.__new__(configure.Setup)
        a.r=Mock()
        a.t=configure.words("en")["setup"]
        a.teams={}
        a.page="home"
        a.busy=a.group=False
        a.panel=a.selection=None
        a.lang="en"
        a.profile="read"
        a.client="chatgpt"
        a.folder=str(self.project)
        a.draw=Mock()
        self.ws=Mock()
        self.view=Mock()
        self.enterContext(patch.dict(sys.modules,workspace=self.ws,team_view=self.view))
        self.choose=self.enterContext(patch.object(configure.filedialog,"askdirectory",return_value=""))

    def test_existing_folder_uses_one_workspace_and_reuses_window(self):
        a=self.app
        a.act("teams")
        a.act("teams")
        self.choose.assert_not_called()
        self.ws.Workspace.assert_called_once_with(self.project)
        self.view.show.assert_called_once_with(a.r,self.ws.Workspace.return_value,"en")
        window=self.view.show.return_value
        window.lift.assert_called_once()
        close=window.bind.call_args.args[1]
        close(Mock(widget=Mock()))
        self.ws.Workspace.return_value.close.assert_not_called()
        close(Mock(widget=window))
        self.ws.Workspace.return_value.close.assert_called_once()
        self.assertFalse(a.teams)

    def test_group_scope_and_panel_owner(self):
        a=self.app
        a.group=True
        a.folder=str(self.root)
        a.selection="a"*64
        a.panel=Mock()
        self.choose.return_value=str(self.project)
        a.open_team(parent=a.panel.r)
        self.choose.assert_called_once_with(parent=a.panel.r,mustexist=True,title=a.t["teamProject"])
        self.ws.Workspace.assert_called_once_with(self.project)
        self.view.show.assert_called_once_with(a.panel.r,self.ws.Workspace.return_value,"en")
        self.assertEqual((a.folder,a.selection,a.group,a.profile),(str(self.root),"a"*64,True,"read"))
        with patch.object(configure,"probe") as probe:
            a.act("primary")
            probe.assert_not_called()

    def test_cancel_invalid_or_busy_never_opens_a_workspace(self):
        a=self.app
        a.folder=""
        a.act("teams")
        self.choose.assert_called_once()
        a.folder=str(configure.HOME)
        with patch.object(configure.messagebox,"showerror") as invalid:
            a.act("teams")
            invalid.assert_called_once()
        a.folder=str(self.project)
        a.busy=True
        a.act("teams")
        self.ws.Workspace.assert_not_called()
        self.view.show.assert_not_called()

    def test_no_window_releases_workspace(self):
        self.view.show.return_value=None
        self.app.act("teams")
        self.ws.Workspace.return_value.close.assert_called_once()
        self.assertFalse(self.app.teams)

    def test_return_focus(self):
        a=self.app
        for action,focus in [("access","read"),("help","access"),("more","cursor"),
                             ("other","more"),("help","primary"),("primary","help")]:
            a.act(action)
            a.draw.assert_called_with(focus)
        self.assertEqual(a.page,"home")

    def test_long_path_keeps_both_ends(self):
        measure=Mock(getlength=len)
        path="D:/"+("new/"*2000)+"Телескоп"
        shown=setup_view.middle_ellipsis(path,measure,40)
        self.assertLessEqual(len(shown),40)
        self.assertTrue(shown.startswith("D:/") and shown.endswith("Телескоп"))
        self.assertIn("…",shown)
        self.assertEqual(setup_view.middle_ellipsis("D:/Demo",measure,40),"D:/Demo")
