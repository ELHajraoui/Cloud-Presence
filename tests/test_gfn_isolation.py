"""Regression checks for standard macOS launch and live-process detection."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
from test_macos_reconnect import cloud_rpc
import gfn_isolation as gfn

class IsolationTests(unittest.TestCase):
    bundle = Path("/Applications/GeForceNOW.app")

    def test_exited_processes_are_not_blockers(self):
        import psutil
        def proc(pid, name, status, path=None, refreshed=None):
            p=MagicMock(pid=pid)
            p.info={"name":name,"exe":path,"status":status}
            p.status.return_value=refreshed or status
            return p
        exe=self.bundle/"Contents/MacOS/GeForceNOW"
        entries=[
            proc(10,"GeForceNOW",psutil.STATUS_ZOMBIE),
            proc(11,"GeForceNOWStreamer",psutil.STATUS_DEAD),
            proc(12,"GeForceNOW",psutil.STATUS_RUNNING,refreshed=psutil.STATUS_ZOMBIE),
            proc(13,"Discord",psutil.STATUS_RUNNING),
            proc(14,"GeForceNOW",psutil.STATUS_SLEEPING),
            proc(15,"Helper",psutil.STATUS_RUNNING,str(self.bundle/"Contents/MacOS/Helper")),
            proc(16,"Custom name",psutil.STATUS_RUNNING,str(exe)),
        ]
        with patch.object(psutil,"process_iter",return_value=entries),patch.object(gfn,"gfn_executable",return_value=exe):
            self.assertEqual(gfn.gfn_processes(self.bundle),[(14,"GeForceNOW"),(16,"Custom name")])

    def test_no_launch_if_running(self):
        with patch.object(gfn.sys,"platform","darwin"),patch.object(gfn,"find_gfn",return_value=self.bundle),patch.object(gfn,"gfn_processes",return_value=[(42,"GeForceNOW")]),patch.object(gfn.subprocess,"run") as launch:
            with self.assertRaisesRegex(RuntimeError,r"GeForceNOW \(PID 42\)"):
                gfn.launch_isolated(MagicMock())
            launch.assert_not_called()

    def test_isolated_launch_exact_command(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime=Path(folder)/"runtime"
            runtime.mkdir(mode=0o700)
            before=os.environ.copy()
            with patch.object(gfn.sys,"platform","darwin"),patch.object(gfn,"find_gfn",return_value=self.bundle),patch.object(gfn,"gfn_processes",return_value=[]),patch.object(gfn.tempfile,"mkdtemp",return_value=str(runtime)),patch.object(gfn.subprocess,"run",return_value=SimpleNamespace(returncode=0,stderr="")) as launch:
                self.assertEqual(gfn.launch_isolated(MagicMock()),str(runtime))
                self.assertEqual(launch.call_args.args[0],["/usr/bin/open","--env",f"XDG_RUNTIME_DIR={runtime}",str(self.bundle)])
                self.assertEqual(os.environ.copy(),before)
                self.assertTrue(runtime.is_dir())

    def test_failure_cleans_empty_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime=Path(folder)/"runtime"
            runtime.mkdir()
            with patch.object(gfn.sys,"platform","darwin"),patch.object(gfn,"find_gfn",return_value=self.bundle),patch.object(gfn,"gfn_processes",return_value=[]),patch.object(gfn.tempfile,"mkdtemp",return_value=str(runtime)),patch.object(gfn.subprocess,"run",return_value=SimpleNamespace(returncode=1,stderr="launch failed")):
                with self.assertRaisesRegex(RuntimeError,"launch failed"):
                    gfn.launch_isolated(MagicMock())
                self.assertFalse(runtime.exists())

    def test_race_checks_existing_app_again(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime=Path(folder)/"runtime"
            runtime.mkdir()
            with patch.object(gfn.sys,"platform","darwin"),patch.object(gfn,"find_gfn",return_value=self.bundle),patch.object(gfn,"gfn_processes",side_effect=[[],[(42,"GeForceNOW")]]),patch.object(gfn.tempfile,"mkdtemp",return_value=str(runtime)),patch.object(gfn.subprocess,"run") as launch:
                with self.assertRaisesRegex(RuntimeError,"PID 42"):
                    gfn.launch_isolated(MagicMock())
                launch.assert_not_called()
                self.assertFalse(runtime.exists())

    def test_normal_fallback_no_override(self):
        with patch.object(gfn.sys,"platform","darwin"),patch.object(gfn,"find_gfn",return_value=self.bundle),patch.object(gfn.subprocess,"run",return_value=SimpleNamespace(returncode=0,stderr="")) as launch:
            gfn.launch_normal(MagicMock())
            self.assertEqual(launch.call_args.args[0],["/usr/bin/open",str(self.bundle)])

if __name__=="__main__": unittest.main()
