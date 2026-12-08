"""Optional, process-scoped local Discord IPC isolation for GeForce NOW.

Uses the legacy macOS sandbox-exec utility, never modifies either application,
and never kills existing processes. The actual rule is tested before launch.
"""
import errno
import json
import os
import plistlib
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

SANDBOX = "/usr/bin/sandbox-exec"
PROBE_DENIED = 41
PROBE_ALLOWED = 42
PROBE_UNAVAILABLE = 43

def discord_paths():
    roots = [os.environ.get("TMPDIR"), tempfile.gettempdir(),
             os.environ.get("XDG_RUNTIME_DIR"), "/tmp", "/private/tmp"]
    # Include both spellings and canonical aliases, even if Discord hasn't
    # created the sockets yet. No wildcards or general network restrictions.
    paths = set()
    for root in filter(None, roots):
        for index in range(10):
            path = os.path.abspath(os.path.join(root, f"discord-ipc-{index}"))
            paths.update((path, os.path.realpath(path)))
    return sorted(paths)

def profile_for(paths):
    lines = ["(version 1)", "(allow default)"]
    for path in sorted(set(paths)):
        if not os.path.isabs(path):
            raise ValueError("Sandbox socket path must be absolute")
        lines.append("(deny network-outbound (remote unix-socket (path-literal "
                     + json.dumps(path, ensure_ascii=False) + ")))")
    return "\n".join(lines) + "\n"

def probe(path):
    # Test only connect(), no Discord protocol handshake or data.
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(0.6)
            client.connect(path)
        return PROBE_ALLOWED
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM):
            return PROBE_DENIED
        return PROBE_UNAVAILABLE

def self_command():
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, str(Path(__file__).with_name("cloud_launcher.py"))]

def check_profile(paths, profile):
    """Fail closed: require a positive block test on a live socket."""
    if not os.path.isfile(SANDBOX):
        raise RuntimeError("macOS sandbox-exec is not available on this Mac.")
    from cloud_rpc import candidates
    live = []
    for path in candidates():
        if probe(path) == PROBE_ALLOWED:
            live.append(path)
    if not live:
        raise RuntimeError("Open Discord desktop first so isolation can be verified.")
    # Check each live socket, not just the first. Never launch if syntax is
    # rejected, protection is ineffective, or the socket disappears mid-test.
    for path in live:
        if path not in paths:
            raise RuntimeError("Discord socket is outside the generated isolation profile.")
        result = subprocess.run([SANDBOX, "-p", profile, *self_command(),
                                 "--discord-isolation-probe", path],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, timeout=10, check=False)
        if result.returncode != PROBE_DENIED:
            reason = result.stderr.decode(errors="replace").strip()
            raise RuntimeError("Could not verify Discord socket isolation "
                               f"({Path(path).name}, code {result.returncode}). "
                               + reason[:300])
    return live

def find_gfn():
    for root in (Path("/Applications"), Path.home() / "Applications"):
        for name in ("NVIDIA GeForce NOW.app", "GeForce NOW.app", "GeForceNOW.app"):
            candidate = root / name
            if (candidate / "Contents" / "Info.plist").is_file():
                return candidate.resolve()
    raise RuntimeError("GeForce NOW was not found in Applications.")

def gfn_executable(bundle):
    with (bundle / "Contents" / "Info.plist").open("rb") as stream:
        name = plistlib.load(stream).get("CFBundleExecutable")
    if not isinstance(name, str) or Path(name).name != name:
        raise RuntimeError("Invalid GeForce NOW executable name.")
    executable = bundle / "Contents" / "MacOS" / name
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise RuntimeError("GeForce NOW executable not found.")
    return executable

def gfn_processes(bundle):
    """Return live blocker identities; exited/zombie processes cannot use IPC."""
    import psutil
    blockers = []
    for proc in psutil.process_iter(["name", "exe", "status"]):
        in_bundle, name, info = False, "", {}
        try:
            info = proc.info
            if info.get("status") in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                continue
            name = (info.get("name") or "").lower().replace(" ", "")
            path = info.get("exe")
            in_bundle = bool(path and Path(path).is_relative_to(bundle))
            if in_bundle or name in ("geforcenow", "geforcenowstreamer", "nvidiageforcenow"):
                # Refresh the state: a process may have exited during enumeration.
                if proc.status() not in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                    blockers.append((proc.pid, info.get("name") or Path(path).name))
        except psutil.AccessDenied:
            # If a matching live process cannot be inspected further, fail safely.
            if in_bundle or name in ("geforcenow", "geforcenowstreamer", "nvidiageforcenow"):
                blockers.append((proc.pid, info.get("name") or "GeForce NOW"))
        except (psutil.NoSuchProcess, OSError):
            continue
    return blockers

def require_stopped(bundle, logger):
    blockers = gfn_processes(bundle)
    if blockers:
        detail = ", ".join(f"{name} (PID {pid})" for pid, name in blockers)
        logger.warning("GeForce NOW launch blocked by live processes: %s", detail)
        raise RuntimeError("Quit GeForce NOW first (Command-Q), then try again. "
                           "Leave Discord open.\n\nStill running: " + detail)

def launch_isolated(logger):
    if sys.platform != "darwin":
        raise RuntimeError("GeForce NOW isolation is macOS-only.")
    bundle = find_gfn()
    require_stopped(bundle, logger)
    executable = gfn_executable(bundle)
    socket_paths = discord_paths()
    profile = profile_for(socket_paths)
    paths = check_profile(socket_paths, profile)
    # If another instance starts during preflight, don't launch it again.
    require_stopped(bundle, logger)
    # Launch the original signed app binary directly, so child processes
    # inherit the policy. No changes to its bundle, permissions, or config.
    child = subprocess.Popen([SANDBOX, "-p", profile, str(executable)],
                             cwd=str(executable.parent), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    logger.info("GeForce NOW isolation requested; pid=%s, verified sockets=%s",
                child.pid, ", ".join(Path(p).name for p in paths))
    return child
