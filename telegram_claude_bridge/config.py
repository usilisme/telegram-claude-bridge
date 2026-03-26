"""
Configuration models for TelegramClaudeBridge.
"""

from __future__ import annotations

import os
import yaml
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SessionConfig:
    """Maps a Telegram chat/user to a project directory and Claude settings."""
    project_dir: str
    label: str = ""                      # Human-readable label (e.g. "equity-research")
    allowed_users: list[int] = field(default_factory=list)  # Telegram user_ids allowed in this session
    model: str = ""                      # Claude model override (empty = CLI default)
    system_prompt: str = ""              # Prepended to every message
    max_turns: int = 10                  # Max back-and-forth turns before resetting

    def __post_init__(self):
        self.project_dir = os.path.expanduser(self.project_dir)
        if not os.path.isdir(self.project_dir):
            raise ValueError(f"project_dir does not exist: {self.project_dir}")


@dataclass
class BridgeConfig:
    """Top-level configuration for the bridge."""
    telegram_token: str
    sessions: dict[str, SessionConfig]   # key = chat_id (str) or "default"
    global_allowed_users: list[int] = field(default_factory=list)
    default_project_dir: str = ""        # Used when chat_id not in sessions
    log_level: str = "INFO"

    @classmethod
    def from_dict(cls, data: dict) -> "BridgeConfig":
        sessions = {}
        for chat_id, cfg in data.get("sessions", {}).items():
            sessions[str(chat_id)] = SessionConfig(**cfg)
        return cls(
            telegram_token=data["telegram_token"],
            sessions=sessions,
            global_allowed_users=data.get("global_allowed_users", []),
            default_project_dir=os.path.expanduser(data.get("default_project_dir", "")),
            log_level=data.get("log_level", "INFO"),
        )

    @classmethod
    def from_yaml(cls, path: str) -> "BridgeConfig":
        with open(os.path.expanduser(path)) as f:
            return cls.from_dict(yaml.safe_load(f))

    @classmethod
    def from_env(cls, default_project_dir: str) -> "BridgeConfig":
        """Minimal config from environment variables — useful for quick setup."""
        token = os.environ.get("TELEGRAM_BOT_TOKEN")
        if not token:
            raise EnvironmentError("TELEGRAM_BOT_TOKEN env var not set")
        allowed = [
            int(u) for u in os.environ.get("TELEGRAM_ALLOWED_USERS", "").split(",") if u.strip()
        ]
        return cls(
            telegram_token=token,
            sessions={},
            global_allowed_users=allowed,
            default_project_dir=os.path.expanduser(default_project_dir),
        )

    def resolve_session(self, chat_id: int) -> Optional[SessionConfig]:
        """Return the SessionConfig for chat_id, or build one from default_project_dir."""
        cfg = self.sessions.get(str(chat_id))
        if cfg:
            return cfg
        if self.default_project_dir and os.path.isdir(self.default_project_dir):
            return SessionConfig(
                project_dir=self.default_project_dir,
                label="default",
                allowed_users=self.global_allowed_users,
            )
        return None
