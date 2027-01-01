"""
Entry point for `python -m c3` and the `c3` console script.
"""

import argparse
import asyncio
import sys


def main() -> None:
    """Main entry point — bootstraps and runs the CLI application."""
    from c3 import __version__

    parser = argparse.ArgumentParser(
        prog="c3", description="Start a C3 coding session in the current folder.",
        epilog="In a session, use /models to choose a model, /help for commands and /q to quit.",
    )
    parser.add_argument("--version", action="version", version=f"c3 {__version__}")
    parser.parse_args()

    # Reconfigure stdout/stderr to UTF-8 on Windows to avoid charmap encoding errors
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
            sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass

    try:
        from c3.cli.app import C3App

        app = C3App()
        asyncio.run(app.run())
    except KeyboardInterrupt:
        # Clean exit on Ctrl+C at the top level
        print("\nGoodbye!")
        sys.exit(0)
    except Exception as e:
        # Last-resort error handler — should never reach here in normal operation
        from rich.console import Console

        console = Console(stderr=True)
        console.print(f"Could not start C3. {e}", markup=False, style="bold red")
        console.print("[dim]Please report this issue.[/dim]")
        sys.exit(1)


if __name__ == "__main__":
    main()
