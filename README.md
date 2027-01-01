# A.L.F.R.E.D.

**Adaptive Learning Framework for Reasoning, Execution and Decision-making**

An open-source, local-first personal AI assistant inspired by the idea of an intelligent digital butler. The long-term goal is to build a modular system for reasoning, voice, contextual memory, task execution and secure automation.

**Version 0.1.0 — foundation MVP**

This version is a working text-based assistant, not a fully autonomous AI. It supports offline commands and optional text-only AI reasoning through a compatible model endpoint. No API key or network connection is needed for offline mode.

## What works today

- Interactive terminal and one-shot commands.
- Explicit, persistent memory stored locally in SQLite.
- Task creation, listing and completion.
- Local time and a personal greeting.
- Settings for the assistant's name, persona and how it addresses you.
- Optional AI-generated answers and plans, with no model-controlled tools.
- Automated unit tests and a GitHub Actions workflow.

## Get started

Install Python 3.11 or newer, then:

```sh
git clone https://github.com/mrrobot368/ALFRED.git
cd ALFRED
python -m alfred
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
| `/memory` | List memories |
| `/forget KEY` | Remove a memory |
| `/task add TITLE` | Add a task |
| `/task list` | List tasks |
| `/task done ID` | Complete a task |
| `/settings` | Show settings |
| `/set KEY VALUE` | Change a setting |
| `/reset KEY` | Restore a setting's default |
| `/time` | Show local date and time |
| `/ask QUESTION` | Ask an explicitly enabled model |
| `/exit` | End the session |

### Settings

| Setting | Values | Default |
| --- | --- | --- |
| `name` | Up to 32 letters or digits | `ALFRED` |
| `persona` | `butler`, `friendly`, `brief` | `butler` |
| `title` | What it calls you, or `none` | `sir` |

For example, `/set persona friendly`. Settings are stored in the local database. With the optional AI model, a persona other than `butler` adds one fixed tone instruction to `/ask` requests. Your `name` and `title` settings are never sent.

Use a one-shot command from a script:

```sh
python -m alfred --command "/task list"
```

Exit codes: 0 for success, 1 for initialization/storage errors, 2 for invalid one-shot commands or failed model requests.

By default, data stays in `~/.alfred/alfred.sqlite3`. Use `--db PATH` or set `ALFRED_DB` to choose another location. The database is not encrypted; do not save secrets. It is never uploaded by ALFRED. Only store data on a trusted device.

## Optional AI model

ALFRED supports endpoints implementing the chat-completions JSON interface. Configure a running local model or a provider that you have authorized. This is not a model bundled with the project.

Set these environment variables in your shell (example for Bash/Zsh, with placeholder values):

```sh
export ALFRED_LLM_ENDPOINT="https://your-provider.example/v1/chat/completions"
export ALFRED_MODEL="your-model-name"
# If your provider requires a key, enter it without shell history:
read -rs ALFRED_API_KEY
export ALFRED_API_KEY
python -m alfred --enable-llm
```

For a trusted local server, the endpoint may use HTTP on loopback, for example `http://127.0.0.1:8080/v1/chat/completions`. Start and configure that server separately. On PowerShell, use `$env:ALFRED_MODEL = "your-model-name"` and equivalent environment assignments; obtain keys securely rather than placing them in source.

Only `/ask` invokes the configured model. Its prompt is sent to the selected endpoint, so do not include private data unless you accept the provider's data policies. Saved memory and tasks are not automatically attached to the request. Remote services may charge separately. The adapter's request/response behavior is covered by mocked tests; real provider compatibility has not yet been validated.

## Project structure

```text
alfred/
  __main__.py    Module entry point
  cli.py         Text interface
  core.py        Command routing and policy
  settings.py    Validated settings and personas
  storage.py     SQLite memory, tasks and settings
  models.py      Optional text-only model adapter
tests/           Automated unit tests
docs/            Architecture and roadmap
.github/         Continuous integration
```

## Development

```sh
python -m unittest discover -s tests -v
python -m alfred --version
```

The CI workflow runs the suite across Windows, macOS and Linux with Python 3.11–3.13. Local testing does not guarantee all CI environments have passed.

- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [Contributing](CONTRIBUTING.md)
- [Security policy](SECURITY.md)

Contributions and ideas are welcome. Start an issue or a focused pull request.

Licensed under the [MIT License](LICENSE).
