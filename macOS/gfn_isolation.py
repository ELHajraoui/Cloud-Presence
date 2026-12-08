"""Mac launch via LaunchServices with optional Discord runtime-directory redirection.

Only the launched GeForce NOW process receives XDG_RUNTIME_DIR. No sandbox,
global environment changes, or changes to either vendor's app are involved.
"""
import os
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

OPEN = "/usr/bin/open"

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
    executable = gfn_executable(bundle)
    for proc in psutil.process_iter(["name", "exe", "status"]):
        in_bundle, name, info = False, "", {}
        try:
            info = proc.info
            if info.get("status") in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                continue
            name = (info.get("name") or "").lower().replace(" ", "")
            path = info.get("exe")
            in_bundle = bool(path and Path(path) == executable)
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

def run_open(bundle, logger, runtime_dir=None):
    args = [OPEN]
    if runtime_dir is not None:
        args.extend(["--env", f"XDG_RUNTIME_DIR={runtime_dir}"])
    args.append(str(bundle))
    result = subprocess.run(args, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, timeout=15, check=False)
    if result.returncode != 0:
        raise RuntimeError("GeForce NOW launch failed: " + (result.stderr.strip() or
                           f"open returned {result.returncode}"))
    logger.info("GeForce NOW LaunchServices request sent; mode=%s",
                "Discord runtime directory" if runtime_dir else "normal")

def launch_isolated(logger):
    if sys.platform != "darwin":
        raise RuntimeError("GeForce NOW launch is macOS-only.")
    bundle = find_gfn()
    require_stopped(bundle, logger)
    # Match the manual command that worked on the user's Mac. Keep this
    # private empty directory available throughout the GeForce NOW session.
    runtime_dir = tempfile.mkdtemp(prefix="cloudpresence-rpc.", dir="/tmp")
    try:
        require_stopped(bundle, logger)
        run_open(bundle, logger, runtime_dir)
    except Exception:
        # Never recursively delete anything created by the launched client.
        try:
            os.rmdir(runtime_dir)
        except OSError:
            pass
        raise
    return runtime_dir

def launch_normal(logger):
    if sys.platform != "darwin":
        raise RuntimeError("GeForce NOW launch is macOS-only.")
    run_open(find_gfn(), logger)
