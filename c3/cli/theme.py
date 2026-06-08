"""
Theme — centralized colors, styles, and branding for the C3 TUI.

All visual constants live here. No hardcoded colors anywhere else.
"""

from __future__ import annotations

from rich.theme import Theme

# ── Color Palette ────────────────────────────────────────────────

# Primary brand colors
BRAND_PRIMARY = "#7C3AED"  # Purple
BRAND_SECONDARY = "#06B6D4"  # Cyan
BRAND_ACCENT = "#F59E0B"  # Amber

# Semantic colors
COLOR_SUCCESS = "#10B981"  # Green
COLOR_ERROR = "#EF4444"  # Red
COLOR_WARNING = "#F59E0B"  # Amber
COLOR_INFO = "#3B82F6"  # Blue
COLOR_DIM = "#6B7280"  # Gray

# Role colors
COLOR_USER = "#3B82F6"  # Blue
COLOR_ASSISTANT = "#7C3AED"  # Purple
COLOR_TOOL = "#06B6D4"  # Cyan
COLOR_SYSTEM = "#6B7280"  # Gray

# ── Rich Theme ───────────────────────────────────────────────────

C3_THEME = Theme(
    {
        # Brand
        "brand": f"bold {BRAND_PRIMARY}",
        "brand.secondary": BRAND_SECONDARY,
        "brand.accent": BRAND_ACCENT,
        # Status
        "success": f"bold {COLOR_SUCCESS}",
        "error": f"bold {COLOR_ERROR}",
        "warning": f"bold {COLOR_WARNING}",
        "info": f"bold {COLOR_INFO}",
        "dim": COLOR_DIM,
        # Roles
        "role.user": f"bold {COLOR_USER}",
        "role.assistant": f"bold {COLOR_ASSISTANT}",
        "role.tool": f"bold {COLOR_TOOL}",
        "role.system": f"bold {COLOR_SYSTEM}",
        # UI elements
        "prompt": f"bold {BRAND_PRIMARY}",
        "prompt.arrow": f"bold {BRAND_SECONDARY}",
        "header": f"bold {BRAND_PRIMARY}",
        "border": COLOR_DIM,
        "key": f"bold {BRAND_ACCENT}",
    }
)

# ── Text Constants ───────────────────────────────────────────────

LOGO = r"""
   ____ _____
  / ___|___ /
 | |     |_ \
 | |___ ___) |
  \____|____/
"""

WELCOME_TEXT = (
    "[brand]C3[/brand] [dim]v{version}[/dim] — "
    "AI coding assistant for your terminal\n"
    "[dim]Model: {model} via {provider}[/dim]\n"
    "[dim]Type your request, or /help for commands[/dim]"
)

GOODBYE_TEXT = "[dim]Goodbye! 👋[/dim]"
