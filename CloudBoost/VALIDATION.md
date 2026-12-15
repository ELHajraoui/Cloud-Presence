# Validation

Executed on Linux (not a macOS test):

- Bash syntax checked for all four shell scripts.
- Both Info.plist files parsed and executable names checked.
- User-level sync guard paused a disposable test process and resumed it after normal stop.
- A process that was already stopped stayed stopped.
- A paused disposable test process resumed when the watchdog's parent was abruptly killed.
- AWDL watchdog shell was tested with a fake ifconfig command: initially UP -> down -> up after session anchor stopped; initially DOWN -> unchanged. Real network interfaces were not modified.
- The installer source and build script matched the standalone source.
- The build script rejected a non-macOS environment as intended.
- ZIP integrity checked.

Pending on macOS: compile Swift/AppKit against the Monterey-compatible SDK, run compiled parser self-tests, validate real CoreWLAN/route/ping results, macOS administrator authorization and restoration, login menu, actual CPU/RAM use, and reproduce GeForce NOW network conditions. The local installer compiles and runs parser self-tests before installing. No performance benchmark or real AWDL restoration is claimed.
