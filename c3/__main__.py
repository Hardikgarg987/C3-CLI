"""
Entry point for `python -m c3` and the `c3` console script.
"""

import asyncio
import sys


def main() -> None:
    """Main entry point — bootstraps and runs the CLI application."""
    if sys.argv[1:] == ["--version"]:
        from c3 import __version__

        print(f"c3 {__version__}")
        return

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
        console.print(f"\n[bold red]Fatal error:[/] {e}")
        console.print("[dim]Please report this issue.[/dim]")
        sys.exit(1)


if __name__ == "__main__":
    main()
