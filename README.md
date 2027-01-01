# C3 · A coding assistant for your terminal

Ask questions about a project, search its files and review proposed edits before they reach disk. C3 works with local Ollama models and asks before every write.

**[Download v0.1.0 alpha](https://github.com/Hardikgarg987/C3-CLI/releases/tag/v0.1.0)** · [Install](#install-c3) · [Try an edit](#try-an-edit) · [Commands](#commands) · [Working safely](#working-safely)

![Illustrated C3 review showing the proposed change from subtraction to addition and the accept or decline prompt](docs/terminal.svg)

**Python 3.11–3.13** · **Ollama** · **MIT** · Tested locally on Windows

## Install C3

Download the [Python wheel](https://github.com/Hardikgarg987/C3-CLI/releases/download/v0.1.0/c3-0.1.0-py3-none-any.whl) and follow the commands below from its folder. The release includes [checksums](https://github.com/Hardikgarg987/C3-CLI/releases/download/v0.1.0/SHA256SUMS) and [verification instructions](RELEASING.md#check-a-download).

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .\c3-0.1.0-py3-none-any.whl
.\.venv\Scripts\c3.exe --version
```

**macOS and Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install ./c3-0.1.0-py3-none-any.whl
.venv/bin/c3 --version
```

Expect `c3 0.1.0`. To use the short `c3` command from another folder, activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. You can also use the full path to the executable.

**From a checkout** with an active environment, run `python -m pip install .` at the repository root. Always install from a local C3 wheel or this checkout. A package index entry named `c3` may belong to another project.

To upgrade, install the new wheel in the same environment with `python -m pip install --upgrade ./NEW_WHEEL.whl`. To remove C3, run `python -m pip uninstall c3` there. Your Ollama models and user settings stay in place.

## First session

Install and start [Ollama](https://ollama.com/download). C3 does not bundle a model. If you need a small local model, run `ollama pull qwen3:0.6b` and wait for the download to finish. A local model requires no API key.

Change to the folder you want to work in and run `c3`. Check the folder and permission mode on the welcome screen. If C3 finds project instructions, review the file before opting in.

1. Type `/models` to see installed models, then `/m 1` to use the first one. Choose the number for your preferred model.
2. Try asking **Explain the structure of this folder.** Review the requested access before allowing it.
3. For an edit, review the file name and the lines marked with + and −. Type **y** to approve once. Press **Enter** or type **n** to decline. Only read tools offer **a** for the session.

If the server is offline, start Ollama in another terminal and use `/s` to check again. Requests blocked during setup are never sent automatically. Use `c3 --help` for startup help without connecting to a model.

## Try an edit

In an empty folder, create a file named `math_demo.py` with this deliberate mistake.

```python
def add(a, b):
    return a - b
```

Run `c3`, choose a model, then ask the following.

> In math_demo.py, replace `a - b` with `a + b` using file_edit. Leave everything else unchanged.

Check that the preview changes only the return line. Press **Enter** to decline and confirm the original file is untouched. Repeat the request and press **y** to apply it. Inspect the file before running any code. Small models can miss arguments or suggest incorrect changes.

## Commands

| Command    | Description |
|-----------|-------------|
| `/help` or `/?` | Show available commands |
| `/compact` | Manually compact conversation |
| `/clear`   | Clear conversation history |
| `/context` | Show context window usage |
| `/status` or `/s` | Check availability, folder and permissions |
| `/models` | List local models and their numbers |
| `/model` or `/m` | Show the active model or switch by name or number |
| `/quit` or `/q` | Exit C3 |

### Running a local session

Use a tool-capable model for file operations. Run `ollama list` in your shell to see installed models. Inside C3, `/model` shows the current model and `/model NAME` selects an installed model on the same local server for this session. A failed switch leaves your current model active. Switching does not download weights or update your configuration.

Start with a small task in a disposable folder. For example, ask C3 to read a short function, fix an arithmetic error and explain the change. Review the proposed diff and check the actual file after the turn. Declining a write stops the turn, including any remaining tool requests. Earlier approved edits stay on disk.

Press Ctrl+C to stop an active generation. If a permission prompt is open, answer `n` to finish the interrupted turn. Already completed edits stay on disk. A failed summary leaves the conversation intact.

## Configuration

To change the defaults, create `~/.c3/config.toml` with your preferred model.

```toml
provider = "ollama"
model = "qwen2.5-coder"
ollama_host = "http://localhost:11434"
max_context_tokens = 8192
permission_mode = "ask_always"
```

Or use environment variables (prefixed with `C3_`):

```bash
export C3_MODEL=qwen2.5-coder
export C3_PROVIDER=ollama
```

### Small local model example

For a short coding task with Qwen3, install the model with `ollama pull qwen3:0.6b` and use these optional settings in your user config. The output cap is deliberately small for this smoke test. Increase it for larger changes. Leave thinking unset for models without that option.

```toml
model = "qwen3:0.6b"
thinking = false
max_context_tokens = 4096
max_output_tokens = 256
```

With the development dependencies installed and local Ollama running, the optional live tests exercise an approved edit and a declined write in temporary folders. Run them in PowerShell with the following commands. These tests use a real model, so results can vary.

```powershell
$env:C3_TEST_LOCAL = "1"
python -m pytest tests/integration/test_live_ollama.py -q
Remove-Item Env:C3_TEST_LOCAL
```

### Read permissions

Keep `ask_always` for unfamiliar projects. Approving a read for the session applies to that tool across the project. Every write still needs an individual review.

For a trusted folder, the following optional settings in your **user** configuration allow directory listing and search without prompting. Search results can include file contents. Keep these user-wide settings off if you regularly open unfamiliar repositories.

```toml
permission_mode = "allow_list"
read_allow_list = "directory_list, grep_search"
```

The other supported read tool is `file_read`. The `tiered` mode approves all three read tools. Project files cannot enable either mode.

### Project instructions

Create a `C3.md` file in your project root to give C3 persistent
context about your project — architecture, conventions, constraints.
At startup, choose whether to include these instructions. Approved instructions survive conversation compaction.

## Working safely

- Local inference needs no API key. Model downloads, dependency installation and the first tokenizer setup can require a network connection. A remote provider receives your prompts and any shared context.
- Start C3 in the project folder you want to share with the model. File tools stay inside that folder. Links, common credential files and selected private directories are excluded. This filter cannot recognize every secret. Use a clean working copy and check what you approve.
- C3 ignores local `.env` files. Export settings in your shell or use the user config above. Environment variables take priority. If using an authenticated Ollama server, set the host and key together in the same source. Local Ollama needs no key. Project-level `.c3.toml` can only suggest a compaction threshold between 0.5 and 0.95.
- Review each diff before approving. A changed file requires a new preview. Text edits preserve consistent line endings and support UTF-8 with or without BOM and a Latin-1 fallback. Mixed endings, binary data, files over 2 MB and previews over 50,000 characters are rejected. New files require a filesystem with hard link support. Keep version control or backups for undo.
- File logging is off by default. Set `C3_DEBUG_LOGGING=true` for rotating diagnostic metadata under the user log directory. Existing logs from earlier versions are left in place.
- These checks protect against accidental access. They do not isolate a running process from concurrent filesystem changes. Avoid running C3 in a directory controlled by another process or user.

## How it works

The [terminal](c3/cli) sends the request to the [engine](c3/core/engine.py), which streams a reply from [Ollama](c3/providers/ollama.py). When the model asks to use a tool, the [pipeline](c3/core/pipeline.py) checks its arguments and project boundaries before requesting permission. Approved writes use the bytes shown in the preview and stop if the file has changed.

## Development checks

With Python 3.11 or newer and uv installed, run the following from the repository root. Replace 3.11 with 3.12 or 3.13 to check another supported interpreter.

```shell
python scripts/check.py 3.11
```

This creates disposable environments, installs the locked development dependencies, runs Ruff, strict mypy and pytest with a 70% coverage requirement, then builds a source distribution and wheel. It installs the wheel outside the checkout, verifies dependencies and checks both CLI entry points with `--version`. Package downloads require network access. The live Ollama tests run separately.

GitHub Actions runs the same checks on pull requests targeting main and pushes to main in public repositories. Private repositories skip the hosted job.

## Release preparation

See the [release guide](RELEASING.md) and [changelog](CHANGELOG.md).

## License

[MIT](LICENSE)