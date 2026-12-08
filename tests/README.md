# macOS RPC regression tests
Run with Python 3.12, from the repository root. Use a fresh upstream checkout (the patch is intentionally not idempotent).
```sh
git clone --depth 1 --branch v3.3.5 https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence.git upstream
python3 macOS/patch_upstream.py upstream
python3 -m pip install pypresence==4.6.2
python3 -m unittest discover -s tests -v
```
The five unit tests mock Discord RPC; the integration test uses the real pypresence client with simulated IPC streams. No credentials, Discord process, or network requests are required by the tests themselves. A live macOS test remains necessary.
