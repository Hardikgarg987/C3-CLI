# Changelog

## 0.1.0

**First alpha for local development.** C3 runs in the terminal and uses Ollama to answer questions, search a project and propose edits.

- Choose an installed model with `/models` and `/m NUMBER`.
- Review changes in a color-coded diff. Press Enter to decline.
- Keep project instructions optional and control read permissions from your user settings.
- Recover from connection failures, interrupt a turn and summarize long conversations.

### Installation

Use Python 3.11–3.13 and a clean virtual environment. Download the wheel and run the following commands from its folder.

```shell
python -m pip install ./c3-0.1.0-py3-none-any.whl
c3 --version
```

Start Ollama with a tool-capable local model. Open a disposable project and run `c3`. Select a model with `/models` and `/m 1`. The wheel contains no model weights. Package installation and model downloads require network access.

### Alpha limitations

Model output varies. Review edits before approving them and keep a backup. C3 restricts file access but does not sandbox the process. Ollama is the supported provider. The other adapters are unfinished. Windows is the locally tested platform.

[Setup and example](https://github.com/Hardikgarg987/C3-CLI#try-an-edit) · [Verify downloads](https://github.com/Hardikgarg987/C3-CLI/blob/v0.1.0/RELEASING.md#check-a-download)
