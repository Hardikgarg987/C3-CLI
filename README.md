## C3 — AI Coding Assistant for Your Terminal

C3 is an alpha-stage AI coding assistant for the terminal.
It runs in your shell, understands your codebase, and helps you code faster through
an LLM-powered agentic loop.

### Quick Start

```bash
# 1. Install Ollama and pull a model
ollama pull qwen2.5-coder

# 2. Install C3
pip install -e .

# 3. Run
c3
```

### Features (V1)

- 🤖 **Agentic loop** — LLM decides what tools to use, executes them, iterates
- 📁 **File tools** — Read, write, and surgically edit files
- 🔐 **Permission system** — Every write requires a fresh review. Read permissions can last for the session.
- 📦 **Context management** — Auto-compaction keeps conversations going
- 🎨 **Rich TUI** — Syntax highlighting, streaming, and styled output
- ⚙️ **Configurable** — User TOML config and environment variables

### Architecture

```
User Input → CLI → Engine (State Machine) → Provider (Ollama)
                       ↕                         ↓
                 Tool Pipeline ← ─ ─ Tool Calls ←┘
                       ↕
                Permission Manager
```

### Commands

| Command    | Description |
|-----------|-------------|
| `/help`    | Show available commands |
| `/compact` | Manually compact conversation |
| `/clear`   | Clear conversation history |
| `/context` | Show context window usage |
| `/model`   | Show active model |
| `/quit`    | Exit C3 |

### Configuration

Create `~/.c3/config.toml`:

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

### Project Memory

Create a `C3.md` file in your project root to give C3 persistent
context about your project — architecture, conventions, constraints.
At startup, choose whether to include these instructions. Approved instructions survive conversation compaction.

### Working safely

- Start C3 in the project folder you want to share with the model. File tools stay inside that folder. Links, common credential files and selected private directories are excluded. This filter cannot recognize every secret. Use a clean working copy and check what you approve.
- C3 ignores local `.env` files. Export settings in your shell or use the user config above. Environment variables take priority. If using an authenticated Ollama server, set the host and key together in the same source. Local Ollama needs no key. Project-level `.c3.toml` can only suggest a compaction threshold between 0.5 and 0.95.
- Review each diff before approving. A changed file requires a new preview. Text edits preserve consistent line endings and support UTF-8 with or without BOM and a Latin-1 fallback. Mixed endings, binary data, files over 2 MB and previews over 50,000 characters are rejected. New files require a filesystem with hard link support. Keep version control or backups for undo.
- File logging is off by default. Set `C3_DEBUG_LOGGING=true` for rotating diagnostic metadata under the user log directory. Existing logs from earlier versions are left in place.
- These checks protect against accidental access. They do not isolate a running process from concurrent filesystem changes. Avoid running C3 in a directory controlled by another process or user.

### License

MIT