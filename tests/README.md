# macOS IPC worker v2 regression tests
Run from the repository root using Python 3.12 and a fresh upstream checkout:
```sh
git clone --depth 1 --branch v3.3.5 https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence.git upstream
python3 -m unittest discover -s tests -p "test_windows_game_resolver.py" -v
python3 macOS/patch_upstream.py upstream
python3 -m unittest discover -s tests -p "test_macos_reconnect.py" -v
python3 -m unittest discover -s tests -p "test_rpc_transport.py" -v
python3 -m unittest discover -s tests -p "test_ipc_integration.py" -v
python3 -m unittest discover -s tests -p "test_gfn_isolation.py" -v
```
Tests cover game transitions, stale socket fallback, fragmented frames, PING/PONG,
correlated acknowledgements, closed pipes, and actual helper process IDs and cleanup.
The real local socket tests skip if the environment blocks AF_UNIX.
Live macOS/Discord validation is still required.

The six launcher regression tests cover the exact LaunchServices command,
environment scoping, stale processes, duplicate-launch guards, failure cleanup,
and the normal fallback. Integrated Mac testing remains necessary.

## Windows game resolver v2
Run `python -m unittest discover -s tests -p 'test_windows_game_resolver.py' -v`.
The tests cover the reported NieR title, local normalization, existing mappings,
ambiguous IDs, background lookup deduplication, retry and game switching, and lobby exclusion.
The detector patch test additionally requires the pinned v3.3.5 source at upstream/src/core/presence_manager.py.
