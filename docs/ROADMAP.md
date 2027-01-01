# Project roadmap

## v0.1 — Foundation (implemented)

- [x] Offline terminal interface
- [x] Explicit memory and task management
- [x] Optional text-only model adapter
- [x] Unit tests and setup documentation
- [x] Multi-platform CI configuration

## v0.2 — Reasoning and user context (implemented, except hosted provider validation)

- [x] Validate a local model (Qwen2.5 3B with `llama-cpp-python`)
- [ ] Validate hosted model providers
- [x] Configurable persona and settings
- [x] User-controlled conversation context and memory permissions
- [x] Structured planning, with testable model responses

## v0.3 — Voice and interface (planned)

- [ ] Speech-to-text and text-to-speech
- [ ] Push-to-talk before wake-word support
- [ ] Original desktop or web dashboard
- [ ] Accessibility and privacy controls

## v0.4 — Approved automation (planned)

- [ ] Typed tool registry with least-privilege permissions
- [ ] Explicit confirmation for actions that have external effects
- [ ] Task scheduling and notifications, with pause and cancel
- [ ] Auditable actions and failure recovery
- [ ] Carefully scoped calendar, email and device integrations

Milestones are proposals, not promised release dates. Each should have tests and a security review before release.
