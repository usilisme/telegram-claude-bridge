"""
CLI entry point: `telegram-claude-bridge`

Examples
--------
# Minimal — bot token from env, all messages → current directory
TELEGRAM_BOT_TOKEN=xxx telegram-claude-bridge --dir .

# With YAML config
telegram-claude-bridge --config ~/.claude/bridge_config.yaml

# Specific project + allowed users
TELEGRAM_BOT_TOKEN=xxx telegram-claude-bridge \
    --dir ~/Projects/equity-research \
    --allow 123456789 987654321
"""

import argparse
import os
import sys

from .bridge import TelegramClaudeBridge
from .config import BridgeConfig, SessionConfig


def main():
    parser = argparse.ArgumentParser(
        prog="telegram-claude-bridge",
        description="Route Telegram messages to Claude Code sessions.",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--config", metavar="PATH", help="Path to YAML config file")
    group.add_argument("--dir", metavar="DIR", help="Project directory (uses TELEGRAM_BOT_TOKEN env var)")

    parser.add_argument(
        "--allow",
        metavar="USER_ID",
        nargs="*",
        type=int,
        default=[],
        help="Telegram user IDs allowed to send messages (default: everyone)",
    )
    parser.add_argument("--model", default="", help="Claude model override")
    parser.add_argument("--log", default="INFO", help="Log level (default: INFO)")

    args = parser.parse_args()

    if args.config:
        cfg = BridgeConfig.from_yaml(args.config)
    else:
        token = os.environ.get("TELEGRAM_BOT_TOKEN")
        if not token:
            print("Error: TELEGRAM_BOT_TOKEN environment variable not set.", file=sys.stderr)
            sys.exit(1)
        project_dir = os.path.abspath(args.dir)
        cfg = BridgeConfig(
            telegram_token=token,
            sessions={},
            global_allowed_users=args.allow,
            default_project_dir=project_dir,
            log_level=args.log,
        )

    bridge = TelegramClaudeBridge(cfg)
    bridge.run()


if __name__ == "__main__":
    main()
