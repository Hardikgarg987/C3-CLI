## C3 — AI Coding Assistant for Your Terminal

C3 is a production-grade, terminal-based AI coding assistant inspired by Claude Code.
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
- 🔐 **Permission system** — Every tool call requires your approval
- 📦 **Context management** — Auto-compaction keeps conversations going
- 🎨 **Rich TUI** — Syntax highlighting, streaming, and styled output
- ⚙️ **Configurable** — TOML config, env vars, CLI args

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
This file survives conversation compaction and is always in context.

### License

MIT