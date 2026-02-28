"""Configuration management with layered priority."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Environment variable prefix
_ENV_PREFIX = "STREAM_CLAUDE_"

# Default configuration values
_DEFAULTS: dict[str, Any] = {
    "model": None,
    "system_prompt": None,
    "max_budget_usd": None,
    "timeout_seconds": 300,
    "allowed_tools": None,
    "permission_mode": None,
    "effort": None,
    "format": "text",
    "include_partial_messages": False,
    "no_session_persistence": True,
    "cwd": None,
    "cli_path": "claude",
    "no_color": False,
}

# Map of config keys to environment variable names
_ENV_MAP: dict[str, str] = {
    "model": f"{_ENV_PREFIX}MODEL",
    "max_budget_usd": f"{_ENV_PREFIX}BUDGET",
    "timeout_seconds": f"{_ENV_PREFIX}TIMEOUT",
    "allowed_tools": f"{_ENV_PREFIX}TOOLS",
    "format": f"{_ENV_PREFIX}FORMAT",
    "permission_mode": f"{_ENV_PREFIX}PERMISSION_MODE",
    "effort": f"{_ENV_PREFIX}EFFORT",
    "cli_path": f"{_ENV_PREFIX}CLI_PATH",
}

# Project config file names (checked in order)
_PROJECT_CONFIG_NAMES = [
    ".stream-claude.json",
    ".stream-claude.yaml",
    ".stream-claude.yml",
]

# Global config path
_GLOBAL_CONFIG_DIR = Path.home() / ".config" / "stream-claude"
_GLOBAL_CONFIG_FILE = _GLOBAL_CONFIG_DIR / "config.json"


@dataclass
class Config:
    """Resolved configuration."""
    model: str | None = None
    system_prompt: str | None = None
    max_budget_usd: float | None = None
    timeout_seconds: float = 300
    allowed_tools: list[str] | None = None
    permission_mode: str | None = None
    effort: str | None = None
    format: str = "text"
    include_partial_messages: bool = False
    no_session_persistence: bool = True
    cwd: str | None = None
    cli_path: str = "claude"
    no_color: bool = False


class ConfigManager:
    """Manage configuration with layered priority.

    Priority (highest to lowest):
    1. CLI flags (explicit kwargs)
    2. Environment variables
    3. Project config file (.stream-claude.json in cwd or parents)
    4. Global config file (~/.config/stream-claude/config.json)
    5. Defaults
    """

    def __init__(self, cwd: str | None = None) -> None:
        self._cwd = cwd or os.getcwd()

    def resolve(self, **overrides: Any) -> Config:
        """Resolve configuration from all sources.

        Args:
            **overrides: CLI flag overrides (highest priority).

        Returns:
            Resolved Config object.
        """
        # Start with defaults
        merged: dict[str, Any] = dict(_DEFAULTS)

        # Layer 4: Global config
        global_conf = self._load_global_config()
        merged.update({k: v for k, v in global_conf.items() if v is not None})

        # Layer 3: Project config
        project_conf = self._load_project_config()
        merged.update({k: v for k, v in project_conf.items() if v is not None})

        # Layer 2: Environment variables
        env_conf = self._load_env_config()
        merged.update({k: v for k, v in env_conf.items() if v is not None})

        # Layer 1: CLI flag overrides
        merged.update({k: v for k, v in overrides.items() if v is not None})

        return self._dict_to_config(merged)

    def _load_global_config(self) -> dict[str, Any]:
        """Load global config from ~/.config/stream-claude/config.json."""
        if not _GLOBAL_CONFIG_FILE.exists():
            return {}
        try:
            with open(_GLOBAL_CONFIG_FILE) as f:
                data = json.load(f)
            logger.debug("Loaded global config from %s", _GLOBAL_CONFIG_FILE)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Failed to load global config: %s", exc)
            return {}

    def _load_project_config(self) -> dict[str, Any]:
        """Load project config by searching cwd and parent directories."""
        search_dir = Path(self._cwd).resolve()

        while True:
            for name in _PROJECT_CONFIG_NAMES:
                config_path = search_dir / name
                if config_path.exists():
                    return self._load_config_file(config_path)

            parent = search_dir.parent
            if parent == search_dir:
                break
            search_dir = parent

        return {}

    def _load_config_file(self, path: Path) -> dict[str, Any]:
        """Load a JSON config file."""
        try:
            with open(path) as f:
                data = json.load(f)
            logger.debug("Loaded config from %s", path)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Failed to load config %s: %s", path, exc)
            return {}

    def _load_env_config(self) -> dict[str, Any]:
        """Load configuration from environment variables."""
        result: dict[str, Any] = {}

        for key, env_var in _ENV_MAP.items():
            value = os.environ.get(env_var)
            if value is None:
                continue

            # Type conversion
            if key == "max_budget_usd":
                try:
                    result[key] = float(value)
                except ValueError:
                    logger.warning("Invalid %s value: %s", env_var, value)
            elif key == "timeout_seconds":
                try:
                    result[key] = float(value)
                except ValueError:
                    logger.warning("Invalid %s value: %s", env_var, value)
            elif key == "allowed_tools":
                result[key] = [t.strip() for t in value.split(",") if t.strip()]
            else:
                result[key] = value

        return result

    def _dict_to_config(self, data: dict[str, Any]) -> Config:
        """Convert a dict to a Config object with type coercion."""
        config = Config()

        config.model = data.get("model")
        config.system_prompt = data.get("system_prompt")

        budget = data.get("max_budget_usd")
        config.max_budget_usd = float(budget) if budget is not None else None

        timeout = data.get("timeout_seconds", 300)
        config.timeout_seconds = float(timeout)

        tools = data.get("allowed_tools")
        if isinstance(tools, str):
            config.allowed_tools = [t.strip() for t in tools.split(",") if t.strip()]
        elif isinstance(tools, list):
            config.allowed_tools = tools
        else:
            config.allowed_tools = None

        config.permission_mode = data.get("permission_mode")
        config.effort = data.get("effort")
        config.format = data.get("format", "text")
        config.include_partial_messages = bool(data.get("include_partial_messages", False))
        config.no_session_persistence = bool(data.get("no_session_persistence", True))
        config.cwd = data.get("cwd")
        config.cli_path = data.get("cli_path", "claude")
        config.no_color = bool(data.get("no_color", False))

        return config
