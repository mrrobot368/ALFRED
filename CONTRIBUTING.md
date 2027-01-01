# Contributing to ALFRED

We welcome contributors interested in AI, software engineering, automation, UX and security.

1. Open an issue describing a bug, feature or proposed architecture change.
2. Fork the repository and create a focused branch.
3. Use Python 3.11+ and keep the offline core dependency-free where practical.
4. Add or update tests and documentation for behavior changes.
5. Run `python -m unittest discover -s tests -v` locally.
6. Submit a pull request describing the change, testing and any security implications.

Do not commit API keys, personal databases, private conversation logs, credentials or proprietary assets. Use synthetic test fixtures. Keep model outputs separate from tool execution, and seek explicit consent for any feature that sends private data or performs external actions.
