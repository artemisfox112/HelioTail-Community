import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
import json
import tempfile
import unittest
from unittest.mock import patch
from workspace import Workspace,validate
from script_launch import launch,SCRIPT_LIMIT,SOURCE_ENV,ARGS_ENV


class ScriptTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.w=Workspace(self.root)
        self.addCleanup(self.w.close)
    def run_script(self,source,**extra):
        # wait_ms bounds a read. A cold PowerShell process can still be active
        # on a busy runner. Keep its session and output without replaying it.
        result=self.w.perform("start_process",dict(shell="powershell",script=source,wait_ms=5000,**extra))
        output=[result["output"]]
        for _ in range(4):
            if not (result["running"] or result.get("more")):
                break
            result=self.w.perform("read_output",dict(session=result["session"],cursor=result["cursor"],wait_ms=5000))
            output.append(result["output"])
        self.assertFalse(result["running"] or result.get("more"),result)
        return dict(result,output="".join(output))

    def test_slow_script_keeps_session_and_output(self):
        first=dict(session="fixture",cursor=2,output="ab",running=True,exit_code=None,wait_reason="timeout")
        last=dict(first,cursor=4,output="cd",running=False,exit_code=1,wait_reason="finished")
        with patch.object(Workspace,"perform",side_effect=[first,last]) as perform:
            result=self.run_script("throw 'fixture error'")
        self.assertEqual([call.args[0] for call in perform.call_args_list],["start_process","read_output"])
        self.assertEqual(perform.call_args.args[1],dict(session="fixture",cursor=2,wait_ms=5000))
        self.assertEqual((result["exit_code"],result["output"]),(1,"abcd"))

    def test_unresponsive_script_is_bounded(self):
        pending=dict(session="fixture",cursor=0,output="",running=True,exit_code=None,wait_reason="timeout")
        with patch.object(Workspace,"perform",return_value=pending) as perform:
            with self.assertRaisesRegex(AssertionError,"running"):
                self.run_script("Write-Output 'fixture'")
        self.assertEqual(perform.call_count,5)

    def test_long_multiline_unicode_and_exit(self):
        source=("# "+("x"*100)+"\n")*210+"Write-Output '\u041f\u0440\u0438\u0432\u0435\u0442'; exit 19"
        self.assertGreater(len(source),8000)
        r=self.run_script(source)
        self.assertFalse(r["running"],r)
        self.assertEqual(r["exit_code"],19,r)
        self.assertIn("\u041f\u0440\u0438\u0432\u0435\u0442",r["output"])
        self.assertEqual(list(self.root.iterdir()),[])
    def test_literal_args_and_environment_cleanup(self):
        vals=['{"x":"quoted \\"text\\""}',"$env:USERPROFILE; exit 99","a\nb","", "\u041f\u0440\u0438\u0432\u0435\u0442","-literal"]
        source="param([string]$a,[string]$b,[string]$c,[string]$d,[string]$e,[string]$f)\nif(Test-Path Env:LC_SCRIPT_SOURCE){exit 91}; if(Test-Path Env:LC_SCRIPT_ARGS){exit 92}; ConvertTo-Json -Compress -InputObject @($a,$b,$c,$d,$e,$f)"
        r=self.run_script(source,script_args=vals)
        self.assertEqual(r["exit_code"],0,r)
        self.assertEqual(json.loads(r["output"]),vals)
        self.assertEqual(list(self.root.iterdir()),[])
    def test_empty_and_single_argument(self):
        for vals in ([],[""],["-name"],["one"]):
            with self.subTest(vals=vals):
                r=self.run_script("ConvertTo-Json -Compress -InputObject @($args)",script_args=vals)
                self.assertEqual(r["exit_code"],0,r)
                self.assertEqual(json.loads(r["output"]),vals)
    def test_exit_and_error_semantics(self):
        for source,expected in [("Write-Output 'ok'",0),("throw 'fixture error'",1),("cmd /d /c exit 23",23),("exit 7",7)]:
            with self.subTest(source=source):
                r=self.run_script(source)
                self.assertEqual(r["exit_code"],expected,r)
    def test_validation(self):
        for args in (dict(shell="powershell"),dict(shell="powershell",command="echo x",script="echo y"),dict(shell="cmd",script="echo x"),dict(shell="powershell",script="echo x",terminal_mode="conpty"),dict(shell="powershell",command="echo x",script_args=[]),dict(shell="powershell",script=" "*4),dict(shell="powershell",script="x"*(SCRIPT_LIMIT+1)),dict(shell="powershell",script="\U0001f600"*(SCRIPT_LIMIT//2+1)),dict(shell="powershell",script="echo x",script_args=["x"*2048]*3)):
            with self.subTest(args=repr(args)[:90]):
                with self.assertRaises(ValueError):validate("start_process",args)
        argv,env=launch(dict(shell="powershell",script="Write-Output 'fixture'",script_args=["abc"]))
        self.assertNotIn("fixture",str(argv))
        self.assertEqual(env[SOURCE_ENV],"Write-Output 'fixture'")
        self.assertEqual(json.loads(env[ARGS_ENV]),["abc"])
