# Security policy

ALFRED is an early, independently developed personal assistant for a trusted local computer. It is not production-hardened. See [the threat model](docs/THREAT_MODEL.md).

- Never commit credentials, private memory or personal databases.
- SQLite is plaintext; it is not encrypted secret storage.
- Models are disabled by default. Remote AI requires `--allow-remote-model`, and remote context requires `--allow-remote-context`. Only explicit prompts and tone are sent to a remote model without the context flag.
- Use `--offline` to block all ALFRED network requests, or `--local-only` to permit a trusted loopback model without online skills. Neither flag isolates other processes or an external model server.
- Model text is never an executable instruction.
- Audit recording is opt-in with `--audit`; events contain only timestamps, categories and outcomes. The log is mutable local data, not a forensic or compliance system.
- Inspect `/privacy` and `/context` before sending personal data. Review each future tool capability before enabling it.
- Do not expose the prototype as a public service.

If you discover a vulnerability, avoid posting sensitive details in a public issue. Use GitHub private vulnerability reporting if enabled, or contact the repository maintainer privately to agree on a responsible disclosure channel. Include reproduction steps with synthetic data, not real secrets.
