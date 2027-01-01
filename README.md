# A.L.F.R.E.D.

**Adaptive Learning Framework for Reasoning, Execution and Decision-making**

*Your digital butler. Your data. Your decisions.*

![Python](https://img.shields.io/badge/Python-3.11%2B-3572A5)
![License](https://img.shields.io/badge/license-MIT-1C8B77)
![Stage](https://img.shields.io/badge/stage-early%20prototype-607D8B)

ALFRED is an original, open-source, local-first personal assistant. Its mission is to combine helpful reasoning with user-controlled memory, transparent permissions and automation that never silently outruns your consent. Built for individuals who want to own their assistant rather than delegate trust to it.

**Version 0.4.0 — security-first model foundation (development)**

This is a working text assistant, not yet an autonomous agent or trained model. The Python core runs without third-party runtime dependencies.

## Privacy by design

| Mode | Models | Online skills |
| --- | --- | --- |
| Default | Disabled | Explicit weather and recipe lookups |
| `--offline` | Disabled | Blocked |
| `--enable-llm --local-only` | Explicitly configured loopback model | Blocked |
| `--enable-llm` | Loopback model only | Explicit lookups |
| `--enable-llm --allow-remote-model` | Configured HTTPS model; no saved context by default | Explicit lookups |

- Remote AI requires separate startup permission; it never silently replaces a local model.
- Remote context requires a second, distinct opt-in. A model cannot grant itself permission.
- Model requests reject redirects and bypass environment HTTP proxies. Only a literal loopback address is allowed for local models; `localhost` is normalized to IPv4 loopback.
- Optional `--audit` records timestamps, action categories and outcomes in local SQLite, never prompts, answers, memory values, task titles, API keys or endpoint URLs. It retains the last 500 events; `/audit` shows the newest 20.
- These controls govern ALFRED's own requests, not the operating system or model server. A local server may itself make external requests; use a trusted installation and OS network controls if necessary.
- Databases are not encrypted. See the [threat model](docs/THREAT_MODEL.md) and [security policy](SECURITY.md).

## What works today

- Interactive terminal and one-shot commands.
- Explicit, persistent memory stored locally in SQLite.
- Task creation, listing and completion.
- Local time and a personal greeting.
- Optional AI-generated answers via a compatible endpoint, including an Ollama configuration preset; no model-controlled tools.
- Explicit offline, local-only and remote-model modes.
- Optional metadata-only security audit log and a privacy status command.
- Structured plans that you can save as tasks.
- Permission rules: ALFRED asks before it deletes, and before any future spending or sending.
- Weather and recipes from free online services.
- Your choice of title, tone and history length.
- Per-memory permission: the model sees only the memories you share.
- Optional follow-up questions, kept for the session only.
- Automated unit tests and a GitHub Actions workflow.

## Get started

Install Python 3.11 or newer, then:

```sh
git clone https://github.com/mrrobot368/ALFRED.git
cd ALFRED
python -m alfred --offline
```

On systems that use `python3`, substitute that command. There are no third-party runtime dependencies.

Try:

```text
You > Hey buddy wake
ALFRED > Hello sir, how can I help you?
You > /remember project ALFRED
ALFRED > Remembered: project
You > /recall project
ALFRED > ALFRED
You > /task add Design the next module
ALFRED > Task #1 added.
You > /task list
ALFRED > #1 [ ] Design the next module
```

### Commands

| Command | Action |
| --- | --- |
| `/help` | Show available commands |
| `/remember KEY VALUE` | Save or update a memory |
| `/recall KEY` | Recall a memory |
| `/memory` | List memories and show which are shared |
| `/memory share KEY` | Let the AI model see one memory |
| `/memory unshare KEY` | Stop sharing a memory |
| `/forget KEY` | Remove a memory, after you type `yes` |
| `/task add TITLE` | Add a task |
| `/task list` | List tasks |
| `/task done ID` | Complete a task |
| `/time` | Show local date and time |
| `/weather [CITY]` | Weather now and for 3 days; `Paris, Texas` narrows the place |
| `/recipe NAME` | Find a recipe by dish or main ingredient |
| `/recipe random` | Show a random recipe |
| `/permissions` | Show what ALFRED must ask you about |
| `/privacy` | Show active privacy and network policy |
| `/audit` | Show recent local security events (if recorded) |
| `/audit clear` | Clear security events after approval |
| `/ask QUESTION` | Ask an explicitly enabled model |
| `/plan GOAL` | Ask the model for a step-by-step plan |
| `/plan show` | Show the last plan in this session |
| `/plan save` | Save the last plan's steps as tasks |
| `/context` | Show what the model can see |
| `/context on`, `off` or `clear` | Control follow-up history for this session |
| `/settings` | List settings |
| `/settings NAME VALUE` | Change a setting; the value `default` resets it |
| `/exit` | End the session |

### Settings

| Name | Values | Default |
| --- | --- | --- |
| `title` | How ALFRED addresses you, up to 32 letters; `none` for no title | `sir` |
| `tone` | `concise`, `friendly`, `formal` or `detailed` (AI answers) | `concise` |
| `turns` | How many recent questions follow-ups include, 1 to 20 | `6` |
| `city` | City for `/weather` without a name; `none` for no city | `none` |
| `units` | `metric` or `imperial` | `metric` |

### Permissions

ALFRED must ask before it spends money, sends a message or deletes anything. Looking up weather or recipes, and writing text without sending it, need no approval. Spending and sending do not exist yet; the rules are there for future skills. They are fixed in the code and cannot be turned off in the settings.

An approval covers one action. Type `yes` straight after the question; any other input cancels. In a one-shot command, add `--yes` to approve, for example `python -m alfred -c "/forget project" --yes`.

### Online services

`/weather` sends the city to [Open-Meteo](https://open-meteo.com/) and `/recipe` sends your search to [TheMealDB](https://www.themealdb.com/). As with any website, they can see your IP address. Nothing else is sent. Both are free without an account for personal, non-commercial use; check their terms before using ALFRED commercially or in an app store. TheMealDB is used with its public test key.

Use a one-shot command from a script:

```sh
python -m alfred --command "/task list"
```

Exit codes: 0 for success, 1 for initialization/storage errors, 2 for invalid or unapproved one-shot commands and failed online requests.

By default, data stays in `~/.alfred/alfred.sqlite3`. Use `--db PATH` or set `ALFRED_DB` to choose another location. The database is not encrypted; do not save secrets. It is never uploaded by ALFRED. Only store data on a trusted device.

**Upgrading from the settings/persona branch (PR #1):** ALFRED automatically migrates the old settings table on startup, preserving saved memory, tasks and settings. Known legacy personas map to the closest v0.3 tone; an existing tone takes precedence. The old custom assistant name stays stored but is not used by v0.3. Back up your database before upgrading: the old settings branch cannot read the migrated settings table.

## Optional AI model

### Local-first: Ollama or a compatible local server

Install [Ollama](https://ollama.com/) separately, download a model appropriate for your machine, and keep its server running locally. In Bash/Zsh:

```sh
export ALFRED_PROVIDER=ollama
export ALFRED_MODEL="your-installed-model-name"
python -m alfred --enable-llm --local-only --audit
```

Then try `/privacy`, `/ask What can you help me with?`, or `/plan Organise my week`. The preset uses Ollama's OpenAI-compatible endpoint on IPv4 loopback (port 11434). There is no automatic model installation or download. The model must already be installed. The transport is tested against a real loopback test server; the new preset has not yet been exercised against a live Ollama model.

To use another chat-completions-compatible local server, set `ALFRED_PROVIDER=compatible`, `ALFRED_LLM_ENDPOINT=http://127.0.0.1:8080/v1/chat/completions`, and the appropriate `ALFRED_MODEL`. Start the server separately. Use an explicit IPv6 loopback address if needed.

### Remote models: deliberate opt-in

```sh
export ALFRED_PROVIDER=compatible
export ALFRED_LLM_ENDPOINT="https://your-provider.example/v1/chat/completions"
export ALFRED_MODEL="your-model-name"
# Only if needed, enter the key without shell history:
read -rs ALFRED_API_KEY
export ALFRED_API_KEY
python -m alfred --enable-llm --allow-remote-model
```

With PowerShell use `$env:ALFRED_MODEL = "your-model-name"` and equivalent environment assignments. Never commit API keys; do not reuse a cloud API key for an untrusted local server. Remote services may charge separately and retain data. Hosted-provider compatibility still needs live validation. ALFRED does not automatically fall back from local to remote. The timeout is configurable using `ALFRED_TIMEOUT` (1–600 seconds; default 30).

### What is sent to the model

- The explicit question or goal, task-specific instructions and tone go to the configured endpoint.
- For local models, the title and memories explicitly shared with `/memory share KEY` are eligible. Session history is off by default; enable it with `/context on`.
- For remote models, title, shared memories and history are **blocked by default**, even if shared in an earlier session. Add `--allow-remote-context` alongside `--allow-remote-model` only after reviewing and accepting what will be sent; memory sharing and history opt-ins still apply.
- Local tasks and unshared memories are not automatically attached. Plan text is not saved unless you type `/plan save`. Model output is never executed.
- Turning off context, changing or unsharing a previously shared memory clears session history in that instance. Restart other running instances after changing sharing permissions. Previously sent data cannot be recalled from a provider.

Use `/privacy` and `/context` to check the policy. Never type secrets into a prompt. Read the [threat model](docs/THREAT_MODEL.md) for limits.

## Phone app

[`web/`](web/README.md) holds a separate, phone-friendly ALFRED that runs as an artifact inside Claude. It keeps its own plans and memories, and does not share data with the Python version. The new CLI privacy modes and audit log do **not** govern that separate Claude artifact.

## Project structure

```text
alfred/
  __main__.py    Module entry point
  cli.py         Text interface
  core.py        Command routing and policy
  permissions.py What needs the user's approval
  web.py         Bounded online lookups
  weather.py     Weather skill
  recipes.py     Recipe skill
  settings.py    Persona settings and validation
  context.py     What the model may see
  planning.py    Structured plan parsing
  storage.py     SQLite memory, tasks and settings
  models.py      Optional text-only model adapter
web/             Phone-friendly app that runs inside Claude
tests/           Automated unit tests
docs/            Architecture and roadmap
.github/         Continuous integration
```

## Development

```sh
python -m unittest discover -s tests -v
node --test web/logic.test.js
python -m alfred --version
```

The CI workflow runs the suite across Windows, macOS and Linux with Python 3.11–3.13. Local testing does not guarantee all CI environments have passed.

- [Architecture](docs/ARCHITECTURE.md)
- [Threat model](docs/THREAT_MODEL.md)
- [Roadmap](docs/ROADMAP.md)
- [Contributing](CONTRIBUTING.md)
- [Security policy](SECURITY.md)

## Project direction

ALFRED takes high-level architectural inspiration from the local-first, composable approach documented by [OpenJarvis](https://github.com/open-jarvis/OpenJarvis). ALFRED is independently implemented and is not a fork, replacement or affiliated project. Its distinguishing priority is explicit control over model destinations, context and future tool execution. Our [roadmap](docs/ROADMAP.md) separates verified functionality from planned capability.

Contributions and ideas are welcome. Start an issue or a focused pull request.

Licensed under the [MIT License](LICENSE).
