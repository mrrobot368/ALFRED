# ALFRED development roadmap

Our goal is a helpful digital butler that the owner controls. Security boundaries are a prerequisite for automation, not a later add-on.

| Milestone | Scope | Status |
| --- | --- | --- |
| v0.1 Foundation | CLI, SQLite memory and tasks, optional model adapter, tests | Implemented |
| v0.2 Reasoning | Settings, explicit memory sharing, session context, structured plans | Implemented |
| v0.3 First skills | Permissions, weather and recipes, independent Claude phone artifact | Implemented |
| v0.4 Security-first model foundation | Explicit remote-model and remote-context gates, offline/local-only mode, Ollama preset, bounded metadata audit, threat model | Development; local tests passed |
| v0.5 Interface and voice | Original ALFRED console; accessible controls; opt-in push-to-talk and speech | Planned |
| v0.6 Approved tools | Typed skill registry, permission previews, scoped adapters, dry runs and tests | Planned |
| v0.7 Scheduling | Local scheduler, notification control, cancellation, retry and failure recovery | Planned |
| v0.8 Personal integrations | User-authorized calendar and task integrations, health and fitness modules, read-only cyber hygiene checks | Planned |
| v0.9 Adaptive memory | Retrieval, explicit retention and deletion, configurable personas, evaluation | Planned |
| v1.0 Personal assistant | Installable desktop packages, backup/migration flows, documentation, cross-platform validation and security review | Planned |

## Before releasing v0.4

- [x] Preserve existing database upgrade and commands.
- [x] Test remote destination and context rejection; offline/local-only policy; audit limits; redirect and proxy isolation via loopback.
- [ ] Run a real installed Ollama model end to end on a contributor's machine.
- [ ] Validate at least one hosted provider using non-sensitive test prompts and explicit consent.
- [ ] Verify GitHub CI for all supported platforms and review the pull request.

A model that has passed a chat test is not authorised to execute tools. Each integration needs an abuse-case review, sandbox and revocation plan. Never promise fully autonomous execution before safety, reliability and access boundaries are verified.

Milestones are proposals, not guaranteed release dates.
