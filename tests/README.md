# macOS IPC worker v2 regression tests
Run from the repository root using Python 3.12 and a fresh upstream checkout:
```sh
git clone --depth 1 --branch v3.3.5 https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence.git upstream
python3 macOS/patch_upstream.py upstream
python3 -m unittest discover -s tests -v
```
Tests cover game transitions, stale socket fallback, fragmented frames, PING/PONG,
correlated acknowledgements, closed pipes, and actual helper process IDs and cleanup.
The real local socket tests skip if the environment blocks AF_UNIX.
Live macOS/Discord validation is still required.

The six launcher regression tests cover the exact LaunchServices command,
environment scoping, stale processes, duplicate-launch guards, failure cleanup,
and the normal fallback. Integrated Mac testing remains necessary.
