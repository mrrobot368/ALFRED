# Architecture

ALFRED is deliberately split into small components that can be independently tested and replaced.

```mermaid
flowchart TD
    U[User] --> CLI[CLI]
    CLI --> C[Explicit command router]
    C --> S[SQLite storage]
    S --> M[Memory]
    S --> T[Tasks]
    S --> P[Settings]
    C -->|Only /ask with opt-in| L[Text-only model adapter]
    L --> E[Configured model endpoint]
    E --> L
    L -->|Text only| C
    C --> CLI
```

## Boundaries

- The CLI accepts interactive text or a single explicit command.
- The core routes only recognized commands. There is no shell execution, arbitrary code evaluation, filesystem browsing or unapproved external action.
- Storage records only memories, tasks and settings requested by the user. Model output is never written to memory or used as a command automatically.
- Model integration is disabled by default. The adapter sends only the explicit prompt and public system instructions, never saved memory. A persona may add one fixed tone instruction; the name and title settings are not sent. HTTPS is required except for loopback; redirects are rejected.
- The local database is plaintext and designed for one trusted user. It is not a hardened secrets store, multi-user service or encrypted vault.
- No background service or schedule is running. Task tracking is not an automatic reminder or execution service.

## Extension strategy

Define small, typed module interfaces and test each boundary. Future tools should expose validated parameters, permission checks, previews, bounded execution, logs and explicit approvals for consequential changes. Do not grant a model direct shell, account or system access.
