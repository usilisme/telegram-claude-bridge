# Telegram Claude Bridge — Quickstart

## 1. Create a Telegram Bot

1. Open Telegram and message [@BotFather](https://t.me/BotFather)
2. Send `/newbot` and follow the prompts
3. Copy the bot token (format: `123456:ABC-DEF...`)

## 2. Install the Library

Create a virtual environment first (required on macOS with Homebrew Python):

```bash
python3 -m venv ~/.claude/telegram-bridge/.venv
source ~/.claude/telegram-bridge/.venv/bin/activate
pip install -e ~/.claude/telegram-bridge
```

Add the activate line to your shell profile to auto-activate it, or re-run it each session:

```bash
echo 'source ~/.claude/telegram-bridge/.venv/bin/activate' >> ~/.zshrc
```

## 3. Configure

**Option A — Environment variables (minimal)**

```bash
export TELEGRAM_BOT_TOKEN="your-bot-token"
export TELEGRAM_ALLOWED_USERS="123456789"   # your Telegram user ID (optional)
```

Find your Telegram user ID by messaging [@userinfobot](https://t.me/userinfobot).

**Option B — YAML config (multi-project)**

```bash
cp ~/.claude/telegram-bridge/bridge_config.example.yaml ~/.claude/bridge_config.yaml
# Edit the file and fill in your token, chat_ids, and project directories
```

## 4. Run

**From a specific project:**

```bash
cd ~/Projects/equity-research
python scripts/start_telegram_bridge.py
```

**From the CLI (any directory):**

```bash
# Uses default_project_dir from YAML config
telegram-claude-bridge --config ~/.claude/bridge_config.yaml

# Or point directly at a project dir
TELEGRAM_BOT_TOKEN=xxx telegram-claude-bridge --dir ~/Projects/my-project
```

## 5. Reuse in Another Project

Copy the launcher script into the new project:

```bash
cp ~/Projects/equity-research/scripts/start_telegram_bridge.py \
   ~/Projects/other-project/scripts/start_telegram_bridge.py
```

Or import the library directly:

```python
import sys, os
sys.path.insert(0, os.path.expanduser("~/.claude/telegram-bridge"))

from telegram_claude_bridge import TelegramClaudeBridge, BridgeConfig

cfg = BridgeConfig.from_env("/path/to/other-project")
TelegramClaudeBridge(cfg).run()
```

## Bot Commands

| Command | Effect |
|---------|--------|
| `/start` | Shows the connected project directory |
| `/reset` | Clears conversation history, starts fresh |
| `/status` | Shows turn count and current session ID |
| Any text | Forwarded to `claude --print` in the project dir |

## Multi-Project YAML Example

```yaml
# ~/.claude/bridge_config.yaml
telegram_token: "YOUR_BOT_TOKEN"
global_allowed_users: [123456789]

sessions:
  "111222333":                        # chat_id → get from @RawDataBot
    project_dir: ~/Projects/equity-research
    label: "Equity Research"
    max_turns: 20

  "444555666":
    project_dir: ~/Projects/other-project
    label: "Other Project"
    max_turns: 10
```

## Environment Variables Reference

| Variable | Description |
|----------|-------------|
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather (required) |
| `TELEGRAM_ALLOWED_USERS` | Comma-separated Telegram user IDs |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR` (default: `INFO`) |
