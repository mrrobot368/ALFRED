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

## v0.3 — Permissions and first skills (implemented)

- [x] Ask before spending, sending or deleting, with safe defaults for new actions
- [x] Weather
- [x] Recipes
- [x] Phone-friendly app that runs inside Claude (`web/`)

## v0.4 — Personal skills (in progress)

- [x] Gym and martial arts trainer
- [ ] News chosen from the user's interests
- [ ] Monitoring of the user's own network

## v0.5 — Voice and interface (planned)

- [ ] Speech-to-text and text-to-speech
- [ ] Push-to-talk before wake-word support
- [ ] Original desktop or web dashboard
- [ ] Accessibility and privacy controls

## v0.6 — Approved automation (planned)

- [ ] Typed tool registry with least-privilege permissions
- [ ] Task scheduling and notifications, with pause and cancel
- [ ] Auditable actions and failure recovery
- [ ] Carefully scoped calendar, email and device integrations

Milestones are proposals, not promised release dates. Each should have tests and a security review before release.
