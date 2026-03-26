"""
TelegramClaudeBridge — core class.

Connects a Telegram bot to one or more Claude Code sessions.
Each Telegram chat_id maps to a project directory and maintains its own
conversation state.
"""

from __future__ import annotations

import logging
from typing import Optional

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from .claude_runner import ClaudeRunner, ConversationState
from .config import BridgeConfig, SessionConfig

logger = logging.getLogger(__name__)

# Telegram message limit (4096 chars). We split longer responses.
TG_MAX_LEN = 4000


class TelegramClaudeBridge:
    """
    Reusable bridge between Telegram and Claude Code.

    Usage (minimal):
        bridge = TelegramClaudeBridge.from_env("/path/to/project")
        bridge.run()

    Usage (full config):
        cfg = BridgeConfig.from_yaml("~/.claude/bridge_config.yaml")
        bridge = TelegramClaudeBridge(cfg)
        bridge.run()
    """

    def __init__(self, config: BridgeConfig):
        self.config = config
        # chat_id -> ConversationState
        self._states: dict[int, ConversationState] = {}
        # chat_id -> ClaudeRunner (cached)
        self._runners: dict[int, ClaudeRunner] = {}

    @classmethod
    def from_env(cls, default_project_dir: str) -> "TelegramClaudeBridge":
        """Quick constructor using environment variables."""
        return cls(BridgeConfig.from_env(default_project_dir))

    @classmethod
    def from_yaml(cls, path: str) -> "TelegramClaudeBridge":
        return cls(BridgeConfig.from_yaml(path))

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def run(self):
        """Start the bot (blocking)."""
        logging.basicConfig(
            level=getattr(logging, self.config.log_level, logging.INFO),
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )
        app = self._build_app()
        logger.info("Starting Telegram-Claude bridge…")
        app.run_polling(allowed_updates=Update.ALL_TYPES)

    # ------------------------------------------------------------------
    # Auth helpers
    # ------------------------------------------------------------------

    def _is_allowed(self, user_id: int, session_cfg: Optional[SessionConfig]) -> bool:
        if self.config.global_allowed_users and user_id in self.config.global_allowed_users:
            return True
        if session_cfg and session_cfg.allowed_users and user_id in session_cfg.allowed_users:
            return True
        # If no allow-list configured, allow everyone
        if not self.config.global_allowed_users and (
            not session_cfg or not session_cfg.allowed_users
        ):
            return True
        return False

    # ------------------------------------------------------------------
    # Session / runner helpers
    # ------------------------------------------------------------------

    def _get_or_create_state(self, chat_id: int, session_cfg: SessionConfig) -> ConversationState:
        if chat_id not in self._states:
            self._states[chat_id] = ConversationState(
                project_dir=session_cfg.project_dir,
                max_turns=session_cfg.max_turns,
            )
        return self._states[chat_id]

    def _get_or_create_runner(self, chat_id: int, session_cfg: SessionConfig) -> ClaudeRunner:
        if chat_id not in self._runners:
            self._runners[chat_id] = ClaudeRunner(
                project_dir=session_cfg.project_dir,
                model=session_cfg.model,
                system_prompt=session_cfg.system_prompt,
            )
        return self._runners[chat_id]

    def _reset_session(self, chat_id: int):
        if chat_id in self._states:
            self._states[chat_id].reset()

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------

    async def _handle_start(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        session_cfg = self.config.resolve_session(chat_id)
        if session_cfg:
            label = session_cfg.label or session_cfg.project_dir
            await update.message.reply_text(
                f"Connected to Claude Code session: *{label}*\n"
                f"Send any message to interact. Use /reset to start a new conversation.",
                parse_mode=ParseMode.MARKDOWN,
            )
        else:
            await update.message.reply_text(
                "No project session configured for this chat. "
                "Add your chat_id to the config or set default_project_dir."
            )

    async def _handle_reset(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        self._reset_session(chat_id)
        await update.message.reply_text("Conversation reset. Starting fresh.")

    async def _handle_status(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        session_cfg = self.config.resolve_session(chat_id)
        state = self._states.get(chat_id)
        if not session_cfg:
            await update.message.reply_text("No session configured.")
            return
        turns = state.turn_count if state else 0
        sid = (state.session_id or "none") if state else "none"
        text = (
            f"*Project:* `{session_cfg.project_dir}`\n"
            f"*Turns:* {turns}/{session_cfg.max_turns}\n"
            f"*Session ID:* `{sid}`"
        )
        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

    async def _handle_message(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        user_id = update.effective_user.id
        text = update.message.text or ""

        session_cfg = self.config.resolve_session(chat_id)
        if not session_cfg:
            await update.message.reply_text(
                "This chat has no associated project directory. See /start."
            )
            return

        if not self._is_allowed(user_id, session_cfg):
            await update.message.reply_text("Unauthorized.")
            return

        state = self._get_or_create_state(chat_id, session_cfg)
        runner = self._get_or_create_runner(chat_id, session_cfg)

        # Auto-reset if max turns exceeded
        if state.turn_count >= state.max_turns:
            state.reset()
            await update.message.reply_text(
                f"[Auto-reset after {state.max_turns} turns. Starting new conversation.]"
            )

        # Show typing indicator while waiting
        await update.message.chat.send_action("typing")

        try:
            response, _ = await runner.run(text, state=state)
        except Exception as exc:
            logger.exception("Claude runner error: %s", exc)
            await update.message.reply_text(f"Error running Claude: {exc}")
            return

        await self._send_chunked(update, response)

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    async def _send_chunked(self, update: Update, text: str):
        """Send a long response as multiple messages if needed."""
        if not text:
            text = "(no response)"
        for i in range(0, len(text), TG_MAX_LEN):
            chunk = text[i : i + TG_MAX_LEN]
            try:
                await update.message.reply_text(f"```\n{chunk}\n```", parse_mode=ParseMode.MARKDOWN)
            except Exception:
                # Fallback: plain text if markdown fails
                await update.message.reply_text(chunk)

    def _build_app(self) -> Application:
        app = Application.builder().token(self.config.telegram_token).build()
        app.add_handler(CommandHandler("start", self._handle_start))
        app.add_handler(CommandHandler("reset", self._handle_reset))
        app.add_handler(CommandHandler("status", self._handle_status))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_message))
        return app
