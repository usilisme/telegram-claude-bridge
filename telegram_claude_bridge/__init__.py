"""
telegram_claude_bridge — Reusable library for routing Telegram messages
to Claude Code CLI sessions in specific project directories.
"""

from .bridge import TelegramClaudeBridge
from .config import BridgeConfig, SessionConfig

__all__ = ["TelegramClaudeBridge", "BridgeConfig", "SessionConfig"]
__version__ = "1.0.0"
