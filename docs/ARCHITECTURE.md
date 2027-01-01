# ALFRED architecture

ALFRED is an independently implemented, local-first assistant. Its defining boundary is between reasoning (untrusted text) and execution (explicit, user-directed commands).

```mermaid
flowchart TD
    U[User] --> CLI[CLI: runtime privacy mode]
    CLI --> C[Explicit command router]
    C --> S[(Local SQLite)]
    S --> M[Memory and tasks]
    S --> A[Optional metadata audit]
    C --> P{Privacy gate}
    P -->|Explicit local AI opt-in| L[Loopback model adapter]
    P -->|Remote opt-in| R[HTTPS model adapter]
    M -->|Shared values only; remote context opt-in| X[Context builder]
    X --> L
    X --> R
    L -->|Untrusted text| V[Text or validated plan]
    R -->|Untrusted text| V
    V --> C
    P -->|Online skills permitted| W[Fixed-host weather and recipe lookups]
    C --> T{Action permission}
    T -->|Confirmed deletion| S
    W --> C
    C --> CLI
```

The CLI disables models unless explicitly enabled; `--offline` blocks all in-process network routes, and `--local-only` permits configured loopback models while blocking public lookups. Remote model requests require a second startup flag. Remote context requires yet another flag. A loopback endpoint is not proof that its server runs a local model; users must trust and configure that server.

## Modules and trust boundaries

| Module | Responsibility |
| --- | --- |
| `cli.py` | Runtime flags; safe terminal display |
| `core.py` | Explicit command router and privacy/approval gates |
| `models.py` | Bounded HTTPS or loopback transport; no redirects or environment proxies |
| `context.py` | Opt-in memories, persona and bounded RAM-only history |
| `planning.py` | Strictly validated plan data, not executable instructions |
| `permissions.py` | Default-deny approval rules for new action types |
| `storage.py` | SQLite state, schema migration and optional bounded metadata audit |
| `web.py` | Fixed-host bounded network lookup helper |

The model cannot invoke tools, revise permissions, initiate spending, send messages or execute shell commands. Plans are saved only when the user explicitly requests it. The audit trail is limited to coarse categories and outcomes; it is not a tamper-proof log.

Storage is plaintext, not a secrets vault. The existing settings migration remains in place. The new audit table is additive; backups are still recommended before upgrading.

## Extension strategy

Future tools must expose typed inputs, validated and bounded execution, least privilege, clear previews, explicit approval for consequential actions, local audit metadata, and revocation. Add policies before enabling new integrations. Do not attach raw agent output directly to a command runner.

High-level local-first and modularity concepts are informed by [OpenJarvis](https://github.com/open-jarvis/OpenJarvis); no OpenJarvis code is included. See the [threat model](THREAT_MODEL.md) for known limits.
