"""Tests for ConfigManager."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from stream_claude.config import ConfigManager, Config, _GLOBAL_CONFIG_FILE


class TestResolveHappyPath:
    """ConfigManager.resolve happy path tests."""

    def test_defaults_only(self, tmp_path, monkeypatch):
        """Resolve with no files, no env, no overrides returns defaults."""
        # Point to a dir without any config files
        monkeypatch.delenv("STREAM_CLAUDE_MODEL", raising=False)
        monkeypatch.delenv("STREAM_CLAUDE_BUDGET", raising=False)
        monkeypatch.delenv("STREAM_CLAUDE_TIMEOUT", raising=False)
        monkeypatch.delenv("STREAM_CLAUDE_TOOLS", raising=False)
        monkeypatch.delenv("STREAM_CLAUDE_FORMAT", raising=False)

        with patch.object(
            ConfigManager, "_load_global_config", return_value={}
        ):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve()

        assert config.model is None
        assert config.timeout_seconds == 300
        assert config.format == "text"
        assert config.cli_path == "claude"
        assert config.no_session_persistence is True

    def test_cli_overrides_take_highest_priority(self, tmp_path, monkeypatch):
        """CLI flag overrides beat everything else."""
        monkeypatch.setenv("STREAM_CLAUDE_MODEL", "haiku")

        with patch.object(
            ConfigManager, "_load_global_config", return_value={"model": "opus"}
        ):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve(model="sonnet")

        assert config.model == "sonnet"

    def test_env_vars(self, tmp_path, monkeypatch):
        """Environment variables are picked up."""
        monkeypatch.setenv("STREAM_CLAUDE_MODEL", "opus")
        monkeypatch.setenv("STREAM_CLAUDE_BUDGET", "5.0")
        monkeypatch.setenv("STREAM_CLAUDE_TIMEOUT", "600")
        monkeypatch.setenv("STREAM_CLAUDE_TOOLS", "Read,Write,Grep")

        with patch.object(
            ConfigManager, "_load_global_config", return_value={}
        ):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve()

        assert config.model == "opus"
        assert config.max_budget_usd == 5.0
        assert config.timeout_seconds == 600.0
        assert config.allowed_tools == ["Read", "Write", "Grep"]

    def test_project_config_file(self, tmp_path, monkeypatch):
        """Project .stream-claude.json is loaded."""
        monkeypatch.delenv("STREAM_CLAUDE_MODEL", raising=False)
        project_config = tmp_path / ".stream-claude.json"
        project_config.write_text(json.dumps({"model": "haiku", "format": "events"}))

        with patch.object(
            ConfigManager, "_load_global_config", return_value={}
        ):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve()

        assert config.model == "haiku"
        assert config.format == "events"

    def test_global_config_file(self, tmp_path, monkeypatch):
        """Global config file is loaded."""
        monkeypatch.delenv("STREAM_CLAUDE_MODEL", raising=False)
        global_data = {"model": "opus", "no_color": True}

        with patch.object(
            ConfigManager, "_load_global_config", return_value=global_data
        ):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve()

        assert config.model == "opus"
        assert config.no_color is True

    def test_priority_order(self, tmp_path, monkeypatch):
        """Priority: CLI > env > project > global > defaults."""
        monkeypatch.setenv("STREAM_CLAUDE_MODEL", "env-model")
        monkeypatch.setenv("STREAM_CLAUDE_FORMAT", "json")

        project_config = tmp_path / ".stream-claude.json"
        project_config.write_text(json.dumps({
            "model": "project-model",
            "format": "events",
            "effort": "high",
        }))

        global_data = {
            "model": "global-model",
            "format": "text",
            "effort": "low",
            "permission_mode": "plan",
        }

        with patch.object(
            ConfigManager, "_load_global_config", return_value=global_data
        ):
            mgr = ConfigManager(cwd=str(tmp_path))
            # CLI overrides model
            config = mgr.resolve(model="cli-model")

        # CLI wins for model
        assert config.model == "cli-model"
        # env wins for format (over project and global)
        assert config.format == "json"
        # project wins for effort (over global)
        assert config.effort == "high"
        # global wins for permission_mode (only source)
        assert config.permission_mode == "plan"


class TestResolveEdgeCases:
    """ConfigManager.resolve edge case tests."""

    def test_env_var_budget_as_float(self, tmp_path, monkeypatch):
        """Budget env var is converted to float."""
        monkeypatch.setenv("STREAM_CLAUDE_BUDGET", "2.5")
        with patch.object(ConfigManager, "_load_global_config", return_value={}):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve()
        assert config.max_budget_usd == 2.5

    def test_env_var_timeout_as_float(self, tmp_path, monkeypatch):
        """Timeout env var is converted to float."""
        monkeypatch.setenv("STREAM_CLAUDE_TIMEOUT", "120.5")
        with patch.object(ConfigManager, "_load_global_config", return_value={}):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve()
        assert config.timeout_seconds == 120.5

    def test_env_var_tools_comma_separated(self, tmp_path, monkeypatch):
        """Tools env var is split on commas."""
        monkeypatch.setenv("STREAM_CLAUDE_TOOLS", "Read, Write , Grep")
        with patch.object(ConfigManager, "_load_global_config", return_value={}):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve()
        assert config.allowed_tools == ["Read", "Write", "Grep"]

    def test_invalid_env_var_budget_ignored(self, tmp_path, monkeypatch):
        """Non-numeric budget env var is ignored."""
        monkeypatch.setenv("STREAM_CLAUDE_BUDGET", "not-a-number")
        with patch.object(ConfigManager, "_load_global_config", return_value={}):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve()
        assert config.max_budget_usd is None

    def test_nonexistent_config_files_silently_skipped(self, tmp_path, monkeypatch):
        """Missing config files are silently skipped."""
        monkeypatch.delenv("STREAM_CLAUDE_MODEL", raising=False)
        # No .stream-claude.json exists in tmp_path
        with patch.object(ConfigManager, "_load_global_config", return_value={}):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve()
        # Should get defaults without error
        assert config.model is None

    def test_malformed_json_config_file_skipped(self, tmp_path, monkeypatch):
        """Malformed JSON config file is skipped with a warning."""
        monkeypatch.delenv("STREAM_CLAUDE_MODEL", raising=False)
        bad_config = tmp_path / ".stream-claude.json"
        bad_config.write_text("{invalid json content!!!")

        with patch.object(ConfigManager, "_load_global_config", return_value={}):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve()
        # Should get defaults without error
        assert config.model is None

    def test_allowed_tools_as_string_in_config(self, tmp_path, monkeypatch):
        """allowed_tools as comma-separated string in config dict gets converted to list."""
        monkeypatch.delenv("STREAM_CLAUDE_TOOLS", raising=False)
        with patch.object(ConfigManager, "_load_global_config", return_value={}):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve(allowed_tools="Read, Write, Grep")
        # _dict_to_config should handle string -> list conversion
        assert config.allowed_tools == ["Read", "Write", "Grep"]

    def test_allowed_tools_as_list_in_config(self, tmp_path, monkeypatch):
        """allowed_tools as list passes through correctly."""
        monkeypatch.delenv("STREAM_CLAUDE_TOOLS", raising=False)
        with patch.object(ConfigManager, "_load_global_config", return_value={}):
            mgr = ConfigManager(cwd=str(tmp_path))
            config = mgr.resolve(allowed_tools=["Read", "Write"])
        assert config.allowed_tools == ["Read", "Write"]
