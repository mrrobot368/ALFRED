# ALFRED threat model (v0.4 prototype)

## Scope and assumptions

One trusted user on a trusted computer, operating the Python CLI. The model service and online responses are untrusted inputs. This project is not a hardened public server, multi-tenant application or OS security boundary. The separate Claude web artifact is outside this CLI threat model.

## Assets and boundaries

- Private stored memory, titles, tasks and settings remain in a local SQLite database.
- API keys come from the process environment, not source or stored memory.
- Session history is opt-in and stays in RAM; data already transmitted to a model cannot be recalled.
- User approval, never model text, determines whether a consequential command executes.

| Threat | Implemented control | Remaining risk |
| --- | --- | --- |
| Accidental cloud disclosure | Model disabled by default; remote models require explicit startup flag; remote context requires separate flag | Explicit prompts/tone still go to provider. Provider may retain or process them elsewhere. |
| Unexpected remote request | Offline blocks ALFRED network routes; local-only permits literal loopback models only and blocks lookups | OS and other processes are not sandboxed; an untrusted local server may forward data. |
| Prompt injection, malicious model response | Text-only adapter; explicit command router; strict plan parser; no model-controlled shell or tools | Advice may be inaccurate or socially manipulative. Treat responses as untrusted. |
| Credential/prompt forwarding | HTTPS for remote endpoints; no URL credentials, redirects or environment proxies for model transport | Trusted configuration, TLS trust store and server security are still required. |
| Memory over-sharing | Exact-value sharing, revoke on update/delete, no automatic tasks, default remote context block | Other running sessions may retain previous history; restart them after revocation. |
| Excessive response or malformed data | Model/lookup response size bounds, timeouts and validation | Network timeouts are not a total wall-clock deadline; resource exhaustion remains possible. |
| Destructive actions | Explicit confirmation for memory deletion and audit clearing, single next-input approval | Confirmation cannot compensate for compromised local OS or users tricked into sharing secrets. |
| Audit privacy and growth | Audit is opt-in, only time/event/outcome, newest 500 events retained, explicit clear | Timestamps reveal activity; log is mutable and clearing isn't guaranteed forensic erasure. |
| Local data theft | Private file creation permissions on POSIX where possible | SQLite remains plaintext, Windows ACLs/existing directory permissions are user-managed; malware or another privileged process may read it. |

## Operational guidance

Run `python -m alfred --offline --audit` for command-only use or `--enable-llm --local-only --audit` with a trusted local model. Inspect `/privacy`, `/context`, and `/audit`. Avoid storing secrets anywhere in ALFRED. Back up the database on a trusted, protected device before upgrades. Do not expose services to public networks.

Read [SECURITY.md](../SECURITY.md) for responsible vulnerability reporting. Claims above apply only to implemented and tested CLI paths. OS sandboxing, encryption, provider-specific consent scopes, multi-process context revocation, secure deletion, fine-grained tool capabilities and hardened background agents remain future work.
