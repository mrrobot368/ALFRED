# Security policy

ALFRED is an early prototype intended for local development on a trusted machine. It is not production-hardened.

- Never put credentials, private memory or personal databases in Git.
- Do not treat the SQLite memory as encrypted secret storage.
- AI access requires explicit opt-in; model text is not an executable instruction.
- Review new tool capabilities and permissions before installing or enabling them.
- Do not expose the prototype as a public service.

If you discover a vulnerability, avoid posting sensitive details in a public issue. Use GitHub's private vulnerability reporting feature if enabled, or contact the repository maintainer privately to agree on a responsible disclosure channel. Include reproduction steps using synthetic data and omit any real secrets.
