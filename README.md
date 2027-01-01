# A.L.F.R.E.D.

**Adaptive Learning Framework for Reasoning, Execution and Decision-making**

An open-source, local-first personal AI assistant inspired by the idea of an intelligent digital butler. The long-term goal is to build a modular system for reasoning, voice, contextual memory, task execution and secure automation.

**Version 0.4.0 — personal trainer**

This version is a working text-based assistant, not a fully autonomous AI. It supports offline commands and optional text-only AI reasoning through a compatible model endpoint. No API key is needed. Only `/weather`, `/recipe`, `/ask` and `/plan` use the network.

## What works today

- Interactive terminal and one-shot commands.
- Explicit, persistent memory stored locally in SQLite.
- Task creation, listing and completion.
- Local time and a personal greeting.
- Optional AI-generated answers, with no model-controlled tools.
- Structured plans that you can save as tasks.
- Permission rules: ALFRED asks before it deletes, and before any future spending or sending.
- Gym and martial arts trainer with a workout log. Works offline.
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
| `/memory` | List memories and show which are shared |
| `/memory share KEY` | Let the AI model see one memory |
| `/memory unshare KEY` | Stop sharing a memory |
| `/forget KEY` | Remove a memory, after you type `yes` |
| `/task add TITLE` | Add a task |
| `/task list` | List tasks |
| `/task done ID` | Complete a task |
| `/time` | Show local date and time |
| `/train setup FOCUS DAYS LEVEL` | Choose a programme, such as `/train setup both 4 beginner` |
| `/train` | Show your next workout |
| `/train week` | Show your whole programme |
| `/train done [NOTE]` | Log the workout and move to the next one |
| `/train lift NAME 60x5` | Log a set as weight x reps; use weight 0 for bodyweight |
| `/train lift NAME` | Show your history for one exercise |
| `/train log` | Show recent training |
| `/train undo` | Remove the last entry, after you type `yes` |
| `/weather [CITY]` | Weather now and for 3 days; `Paris, Texas` narrows the place |
| `/recipe NAME` | Find a recipe by dish or main ingredient |
| `/recipe random` | Show a random recipe |
| `/permissions` | Show what ALFRED must ask you about |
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

### Trainer

Choose a focus (`gym`, `martial` or `both`), 1 to 5 days a week, and a level (`beginner`, `intermediate` or `advanced`). Workouts come in order, not on fixed weekdays, so a missed day does not matter. Martial arts sessions are solo drills without contact. Weights use kilograms or pounds, following the `units` setting. Changing your programme keeps your log.

These are general programmes, not medical advice. ALFRED cannot see your form. If you have an injury or a health condition, ask a doctor first. The log stays in your local database and is never sent to the AI model.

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

Local models can be slow. Set `ALFRED_TIMEOUT` to wait longer than the default 30 seconds, up to 600.

### What is sent to the model

Only `/ask` and `/plan` contact the configured model. Do not include or share private data unless you accept the provider's data policies. Each request contains:

- your question or goal, and ALFRED's instructions with your title and tone;
- memories you shared with `/memory share KEY`. Changing or forgetting a memory ends its sharing;
- for `/ask` only, recent questions and answers if you turned on `/context on`. This history is held in RAM, is never written to disk, and is cleared when you turn it off, exit, or stop sharing a memory.

Tasks and unshared memories are never attached. Plans are only text until you type `/plan save`, which must be in the same session. Remote services may charge separately. The automated tests mock the model. Version 0.2 was also run by hand against a local Qwen2.5 3B model served by `llama-cpp-python`; hosted providers have not yet been validated. Weather and recipes were checked against the live services for version 0.3. Small models can give wrong answers, so check important facts.

## Phone app

[`web/`](web/README.md) holds a separate, phone-friendly ALFRED that runs as an artifact inside Claude. It keeps its own plans and memories, and does not share data with the Python version.

## Project structure

```text
alfred/
  __main__.py    Module entry point
  cli.py         Text interface
  core.py        Command routing and policy
  permissions.py What needs the user's approval
  web.py         Bounded online lookups
  training.py    Trainer programmes and log
  weather.py     Weather skill
  recipes.py     Recipe skill
  settings.py    Persona settings and validation
  context.py     What the model may see
  planning.py    Structured plan parsing
  storage.py     SQLite memory, tasks, settings and training log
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
- [Roadmap](docs/ROADMAP.md)
- [Contributing](CONTRIBUTING.md)
- [Security policy](SECURITY.md)

Contributions and ideas are welcome. Start an issue or a focused pull request.

Licensed under the [MIT License](LICENSE).
