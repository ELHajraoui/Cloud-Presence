"""No Mac required for profile span, preflight and launch safety tests."""
import errno
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
from test_macos_reconnect import cloud_rpc
import gfn_isolation as gfn

class IsolationTests(unittest.TestCase):
    def test_profile_denies_only_named_sockets(self):
        paths=["/tmp/discord-ipc-0","/private/tmp/discord-ipc-1"]
        rules=gfn.profile_for(paths).splitlines()
        self.assertEqual(rules[:2],["(version 1)","(allow default)"])
        self.assertEqual(len(rules),4)
        self.assertTrue(all(line.startswith("(deny network-outbound (remote unix-socket (path-literal ") for line in rules[2:]))
        self.assertFalse(any("remote ip" in line or "remote tcp" in line for line in rules))
        self.assertIn('"/tmp/discord-ipc-0"',rules[-1])
        with self.assertRaises(ValueError): gfn.profile_for(["relative"])
    def test_paths_cover_all_indices(self):
        with patch.dict(os.environ,{"TMPDIR":"/private/var/folders/test/T/"}):
            paths=gfn.discord_paths()
        for i in range(10):
            self.assertIn(f"/private/var/folders/test/T/discord-ipc-{i}",paths)
            self.assertIn(f"/tmp/discord-ipc-{i}",paths)
    def test_preflight_fails_if_socket_still_accessible(self):
        with patch("os.path.isfile",return_value=True),patch.object(cloud_rpc,"candidates",return_value=iter(["/tmp/discord-ipc-0"])),patch.object(gfn,"probe",return_value=gfn.PROBE_ALLOWED),patch.object(gfn.subprocess,"run",return_value=SimpleNamespace(returncode=gfn.PROBE_ALLOWED,stderr=b"")):
            with self.assertRaisesRegex(RuntimeError,"Could not verify"):
                gfn.check_profile(["/tmp/discord-ipc-0"],gfn.profile_for(["/tmp/discord-ipc-0"]))
    def test_preflight_positive_on_multiple_live_sockets(self):
        paths=["/tmp/discord-ipc-0","/tmp/discord-ipc-1"]
        with patch("os.path.isfile",return_value=True),patch.object(cloud_rpc,"candidates",return_value=iter(paths)),patch.object(gfn,"probe",return_value=gfn.PROBE_ALLOWED),patch.object(gfn.subprocess,"run",return_value=SimpleNamespace(returncode=gfn.PROBE_DENIED,stderr=b"")) as run:
            self.assertEqual(gfn.check_profile(paths,gfn.profile_for(paths)),paths)
            self.assertEqual(run.call_count,2)
            self.assertEqual(run.call_args_list[0].args[0][-2:],["--discord-isolation-probe",paths[0]])
    def test_exited_processes_are_not_blockers(self):
        import psutil
        bundle=Path("/Applications/GeForceNOW.app")
        def proc(pid, name, status, path=None, refreshed=None):
            p=MagicMock(pid=pid)
            p.info={"name":name,"exe":path,"status":status}
            p.status.return_value=refreshed or status
            return p
        entries=[
            proc(10,"GeForceNOW",psutil.STATUS_ZOMBIE),
            proc(11,"GeForceNOWStreamer",psutil.STATUS_DEAD),
            proc(12,"GeForceNOW",psutil.STATUS_RUNNING,refreshed=psutil.STATUS_ZOMBIE),
            proc(13,"Discord",psutil.STATUS_RUNNING),
            proc(14,"GeForceNOW",psutil.STATUS_SLEEPING),
            proc(15,"Helper",psutil.STATUS_RUNNING,str(bundle/"Contents/MacOS/Helper")),
        ]
        with patch.object(psutil,"process_iter",return_value=entries):
            self.assertEqual(gfn.gfn_processes(bundle),[(14,"GeForceNOW"),(15,"Helper")])
    def test_blocker_message_includes_exact_pid(self):
        with patch.object(gfn,"gfn_processes",return_value=[(42,"GeForceNOW")]):
            with self.assertRaisesRegex(RuntimeError,"GeForceNOW \(PID 42\)"):
                gfn.require_stopped(Path("/Applications/GeForceNOW.app"),MagicMock())
    def test_no_launch_if_running(self):
        with patch.object(gfn.sys,"platform","darwin"),patch.object(gfn,"find_gfn",return_value=Path("/Applications/NVIDIA GeForce NOW.app")),patch.object(gfn,"gfn_processes",return_value=[(42,"GeForceNOW")]),patch.object(gfn.subprocess,"Popen") as launch:
            with self.assertRaisesRegex(RuntimeError,"Quit GeForce NOW"):
                gfn.launch_isolated(MagicMock())
            launch.assert_not_called()
    def test_launch_after_verified_profile(self):
        bundle=Path("/Applications/NVIDIA GeForce NOW.app")
        bin=bundle/"Contents/MacOS/GeForceNOW"
        with patch.object(gfn.sys,"platform","darwin"),patch.object(gfn,"find_gfn",return_value=bundle),patch.object(gfn,"gfn_processes",return_value=[]),patch.object(gfn,"gfn_executable",return_value=bin),patch.object(gfn,"check_profile",return_value=["/tmp/discord-ipc-0"]) as check,patch.object(gfn.subprocess,"Popen") as launch:
            gfn.launch_isolated(MagicMock())
            check.assert_called_once()
            self.assertEqual(launch.call_args.args[0][0],gfn.SANDBOX)
            self.assertEqual(launch.call_args.args[0][-1],str(bin))

if __name__=="__main__": unittest.main()
