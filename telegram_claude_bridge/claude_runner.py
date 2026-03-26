"""
Wraps the Claude Code CLI to run prompts inside a project directory.
Supports streaming output and conversation continuity via --resume.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import AsyncIterator, Optional

logger = logging.getLogger(__name__)

CLAUDE_BIN = shutil.which("claude") or "claude"


@dataclass
class ConversationState:
    """Tracks an ongoing conversation with Claude in a project directory."""
    project_dir: str
    session_id: Optional[str] = None  # Claude --resume session ID
    turn_count: int = 0
    max_turns: int = 10

    def reset(self):
        self.session_id = None
        self.turn_count = 0


class ClaudeRunner:
    """
    Runs `claude --print` in a specified project directory and returns output.

    Conversation continuity: Claude Code supports `--resume <session-id>` and
    `--continue` to pick up the last conversation, so multi-turn chats work.
    """

    def __init__(self, project_dir: str, model: str = "", system_prompt: str = ""):
        self.project_dir = os.path.expanduser(project_dir)
        self.model = model
        self.system_prompt = system_prompt

    def _build_cmd(
        self,
        prompt: str,
        session_id: Optional[str] = None,
        resume_last: bool = False,
    ) -> list[str]:
        cmd = [CLAUDE_BIN, "--print", "--output-format", "json"]
        if self.model:
            cmd += ["--model", self.model]
        if session_id:
            cmd += ["--resume", session_id]
        elif resume_last:
            cmd += ["--continue"]
        if self.system_prompt:
            # Prepend system context to the prompt
            prompt = f"{self.system_prompt}\n\n{prompt}"
        cmd.append(prompt)
        return cmd

    async def run(
        self,
        prompt: str,
        state: Optional[ConversationState] = None,
    ) -> tuple[str, Optional[str]]:
        """
        Run prompt in project_dir.

        Returns (response_text, new_session_id).
        Pass `state` to enable conversation continuity.
        """
        session_id = state.session_id if state else None
        cmd = self._build_cmd(prompt, session_id=session_id)

        logger.debug("Running: %s in %s", " ".join(cmd), self.project_dir)

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=self.project_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()

        if proc.returncode != 0:
            err = stderr.decode().strip()
            logger.warning("Claude exited %d: %s", proc.returncode, err)
            return f"[Claude error {proc.returncode}]: {err}", session_id

        raw = stdout.decode().strip()
        response_text, new_session_id = self._parse_output(raw)

        if state is not None:
            state.session_id = new_session_id or state.session_id
            state.turn_count += 1

        return response_text, new_session_id

    async def stream(
        self,
        prompt: str,
        state: Optional[ConversationState] = None,
    ) -> AsyncIterator[str]:
        """
        Stream output tokens as they arrive (uses --output-format stream-json).
        Yields text chunks. Final chunk includes the session_id via a sentinel.
        """
        session_id = state.session_id if state else None
        cmd = [CLAUDE_BIN, "--print", "--output-format", "stream-json"]
        if self.model:
            cmd += ["--model", self.model]
        if session_id:
            cmd += ["--resume", session_id]
        if self.system_prompt:
            prompt = f"{self.system_prompt}\n\n{prompt}"
        cmd.append(prompt)

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=self.project_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        new_session_id = None
        async for line in proc.stdout:
            try:
                event = json.loads(line.decode())
            except json.JSONDecodeError:
                continue

            etype = event.get("type", "")
            if etype == "assistant":
                for block in event.get("message", {}).get("content", []):
                    if block.get("type") == "text":
                        yield block["text"]
            elif etype == "result":
                new_session_id = event.get("session_id")

        await proc.wait()

        if state is not None and new_session_id:
            state.session_id = new_session_id
            state.turn_count += 1

    @staticmethod
    def _parse_output(raw: str) -> tuple[str, Optional[str]]:
        """Parse JSON or plain text output from Claude CLI."""
        try:
            data = json.loads(raw)
            # Claude --output-format json returns {"result": "...", "session_id": "..."}
            text = data.get("result") or data.get("content") or str(data)
            sid = data.get("session_id")
            return text, sid
        except (json.JSONDecodeError, AttributeError):
            return raw, None
