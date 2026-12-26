"""Edge startup, cancellation and result boundaries. No real owner browser profile."""
from pathlib import Path
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import team_browser as edge
import team_tests


class Startup(unittest.TestCase):
    def setUp(self):
        self.stop=threading.Event()
        self.now=0
        self.clock=self.enterContext(patch.object(edge,"time"))
        self.clock.monotonic.side_effect=lambda:self.now
        self.clock.sleep.side_effect=self.advance
        self.low=self.enterContext(patch.object(edge,"_low_memory",return_value=False))

    def advance(self,seconds):
        self.now+=seconds

    def test_wait_recover_and_preserve_original_deadline(self):
        self.low.side_effect=[True,True,False,False]
        launch=Mock(side_effect=[(73,b""),(0,b"result")])
        self.assertEqual(edge._run_browser(launch,self.stop,30),"result")
        self.assertGreaterEqual(self.now,.79)
        self.assertEqual([x.args[0] for x in launch.call_args_list],[30,30])

    def test_under_pressure_pause_without_launching(self):
        self.low.return_value=True
        launch=Mock()
        with self.assertRaisesRegex(edge.ProviderError,"^EDGE_MEMORY_LOW$"):
            edge._run_browser(launch,self.stop,30)
        launch.assert_not_called()
        self.assertLess(self.now,6.2)

    def test_timeout_and_cancel_during_wait(self):
        self.low.return_value=True
        launch=Mock()
        with self.assertRaisesRegex(edge.ProviderError,"^TEST_TIMEOUT$"):
            edge._run_browser(launch,self.stop,.25)
        self.clock.sleep.side_effect=lambda _:self.stop.set()
        with self.assertRaises(InterruptedError):
            edge._run_browser(launch,self.stop,30)
        launch.assert_not_called()

    def test_launch_retries_once_but_does_not_repeat_tests(self):
        for result,expected,calls in [
                ((73,b""),"BROWSER_FAILED_LAUNCH",2),
                ((73,b"private"),"BROWSER_FAILED",1),
                ((74,b"private"),"BROWSER_FAILED_CLOSED",1),
                ((2,b"private"),"BROWSER_FAILED",1)]:
            with self.subTest(result=result):
                launch=Mock(return_value=result)
                with self.assertRaisesRegex(edge.ProviderError,"^"+expected+"$"):
                    edge._run_browser(launch,self.stop,30)
                self.assertEqual(launch.call_count,calls)
        failed=Mock(return_value=(0,b'{"failures":1}'))
        self.assertEqual(edge._run_browser(failed,self.stop,30),'{"failures":1}')
        failed.assert_called_once()

    def test_retry_cannot_extend_timeout(self):
        def slow(end):
            self.advance(end-.25)
            return 73,b""
        launch=Mock(side_effect=slow)
        with self.assertRaisesRegex(edge.ProviderError,"^TEST_TIMEOUT$"):
            edge._run_browser(launch,self.stop,30)
        launch.assert_called_once()


class DisposableProfile(unittest.TestCase):
    def test_windows_profile_layout_is_private_and_complete(self):
        with tempfile.TemporaryDirectory(prefix="edge test ") as parent:
            root=Path(parent).resolve()
            with patch.dict(os.environ, USERPROFILE="owner", LOCALAPPDATA="owner",
                            APPDATA="owner", HOME="owner", HOMEDRIVE="Z:",
                            HOMEPATH="owner", NODE_OPTIONS="owner", GITHUB_TOKEN="owner"):
                env=edge._browser_env(root)
            home=Path(env["USERPROFILE"])
            self.assertEqual(home,root/"profile")
            self.assertEqual(Path(env["HOMEDRIVE"]+env["HOMEPATH"]),home)
            self.assertEqual(Path(env["APPDATA"]),home/"AppData"/"Roaming")
            self.assertEqual(Path(env["LOCALAPPDATA"]),home/"AppData"/"Local")
            self.assertEqual(env["TMP"],env["TEMP"])
            self.assertNotIn("owner",env.values())
            for name in ("USERPROFILE","APPDATA","LOCALAPPDATA","TEMP"):
                path=Path(env[name])
                self.assertTrue(path.is_dir() and path.resolve().is_relative_to(root))
        self.assertFalse(home.exists())


class NativeContexts(unittest.TestCase):
    def test_single_loopback_browser_fresh_contexts(self):
        spec="""import { test, expect } from '@playwright/test';
for (const n of [1,2]) test('isolated '+n,async({page},info)=>{
  const opts=info.project.use;
  const endpoint=new URL(opts.connectOptions.wsEndpoint);
  expect(endpoint.protocol).toBe('ws:');
  expect(endpoint.hostname).toBe('127.0.0.1');
  expect(endpoint.pathname.length).toBeGreaterThanOrEqual(24);
  expect(opts.launchOptions.chromiumSandbox).toBe(true);
  await page.goto('/');
  expect(await page.evaluate(()=>localStorage.getItem('marker'))).toBeNull();
  await page.evaluate(()=>localStorage.setItem('marker','used'));
});"""
        result=team_tests.run_suite({"index.html":"OK"},{"context.spec.ts":spec},
                                    threading.Event(),js_runner="playwright")
        self.assertEqual(result,dict(ran=4,errors=0,skipped=0,failures=0,issues=[]))
