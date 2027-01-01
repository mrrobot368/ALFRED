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
    C --> X[Context builder]
    M -->|Shared keys only| X
    P --> X
    X -->|Only /ask and /plan with opt-in| L[Text-only model adapter]
    L --> E[Configured model endpoint]
    E --> L
    L -->|Text only| C
    L -->|Plan text| V[Plan validator]
    V --> C
    C --> G[Trainer]
    S --> G
    C --> A{Permission rules}
    A -->|Lookup allowed| W[Weather and recipe skills]
    A -->|Delete: after user types yes| S
    W --> C
    C --> CLI
```

## Boundaries

- The CLI accepts interactive text or a single explicit command.
- The core routes only recognized commands. There is no shell execution, arbitrary code evaluation, filesystem browsing or unapproved external action.
- Storage records only memories, tasks, settings and sharing permissions requested by the user. Model output is never written to storage or used as a command automatically. `/plan save` stores a validated plan's step titles as tasks when the user types it.
- Model integration is disabled by default. Each request holds the explicit prompt, the system instructions with the user's persona settings, and memories the user has shared. `/ask` adds session history only when the user turns it on. HTTPS is required except for loopback; redirects are rejected.
- Sharing permission covers one exact value: changing or forgetting a memory revokes it. Revoking also clears session history, because earlier answers may repeat the value.
- `permissions.py` decides which actions need approval. Anything not explicitly allowed needs it, so a new action type is safe by default. A new skill must pass its actions through `Alfred._request`.
- An approval covers one action and only the next user input. Model output is never read as an answer.
- Weather and recipe lookups use fixed HTTPS hosts with a timeout and size limit, and reject redirects. Replies are untrusted text.
- The trainer uses fixed programmes, not model output. Its log is stored locally and is never added to model requests.
- Session history lives in RAM, is limited by turns and size, and is never written to disk.
- Plan replies are untrusted. They are parsed as JSON with strict types, step counts and lengths, and rejected if they do not fit.
- The v0.2 tables are additions, so a v0.1 database opens without conversion and v0.1 can still open it.
- The local database is plaintext and designed for one trusted user. It is not a hardened secrets store, multi-user service or encrypted vault.
- No background service or schedule is running. Task tracking is not an automatic reminder or execution service.

## Extension strategy

Define small, typed module interfaces and test each boundary. Future tools should expose validated parameters, permission checks, previews, bounded execution, logs and explicit approvals for consequential changes. Do not grant a model direct shell, account or system access.
