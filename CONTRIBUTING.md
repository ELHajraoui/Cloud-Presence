# Contributing to Cloud Presence

Cloud Presence is an independently maintained, early-stage desktop integration for GeForce NOW and Discord Rich Presence. Bug reports, documentation fixes, and platform-specific regression tests are welcome.

## Report a bug

Open an issue with your operating system and version, Cloud Presence version, whether Discord and GeForce NOW were running, the expected behavior, and steps to reproduce. Redact account identifiers, private paths, session history, tokens and personal data before attaching logs. Do not post authentication data or cookies.

## Submit a change

1. Open an issue or describe the intended change in a pull request.
2. Keep macOS and Windows behavior separate where appropriate, and preserve upstream copyright and usage notices.
3. Add focused tests for changes to session detection, title normalization, or IPC behavior. Consult [the test notes](tests/README.md) for the available tests and their dependencies.
4. Include the test command and outcomes in the pull request. Distinguish simulated testing from live testing on actual macOS or Windows hardware.

Do not introduce credential collection, reward or quest automation, fake activity, or changes that require bypassing a platform's security controls. Use the software and its dependencies in accordance with applicable third-party platform terms.

This repository's original Cloud Presence components are released under [MIT](LICENSE). Upstream material retains its own [license and usage notice](UPSTREAM-LICENSE.txt).
