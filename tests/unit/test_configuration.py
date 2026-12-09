"""Configuration loading, validation and environment overrides."""

from collections.abc import Callable
from pathlib import Path

import pytest

from warehouse_manager.config import ENV_THRESHOLD, load_config
from warehouse_manager.exceptions import ConfigurationError


def test_config_is_loaded_with_paths_relative_to_file(
    config_file: Callable[..., Path], tmp_path: Path
) -> None:
    config = load_config(config_file(threshold=7))
    assert config.processing.low_stock_threshold == 7
    assert config.input_path == tmp_path / "stock.csv"
    assert config.processing.allowed_categories == {"electronics", "accessories"}


def test_environment_variable_overrides_threshold(
    config_file: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ENV_THRESHOLD, "42")
    assert load_config(config_file(threshold=7)).processing.low_stock_threshold == 42


def test_invalid_environment_variable(
    config_file: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ENV_THRESHOLD, "many")
    with pytest.raises(ConfigurationError, match="must be an integer"):
        load_config(config_file())


def test_without_environment_variable_yaml_value_is_used(
    config_file: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(ENV_THRESHOLD, raising=False)
    assert load_config(config_file(threshold=3)).processing.low_stock_threshold == 3


def test_negative_threshold_is_rejected(config_file: Callable[..., Path]) -> None:
    with pytest.raises(ConfigurationError, match=">= 0"):
        load_config(config_file(threshold=-1))


def test_missing_config_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="not found") as error_info:
        load_config(tmp_path / "config.yaml")
    assert isinstance(error_info.value.__cause__, FileNotFoundError)


@pytest.mark.parametrize(
    "content, message",
    [
        ("input: [unclosed", "Invalid YAML"),
        ("- just\n- a list\n", "root must be a mapping"),
        ("version: 1\noutput: {path: out.json}\n", "KeyError"),
        ("version: 2\ninput: {path: a.csv}\noutput: {path: o.json}\n", "unsupported"),
        ("input: {path: a.txt}\noutput: {path: o.json}\n", "Unsupported input format"),
        ("input: {path: a.csv}\noutput: {path: o.csv}\n", ".json extension"),
        ("input: {path: a.csv}\noutput: {path: o.json}\nlogging: {level: LOUD}\n", "log level"),
    ],
)
def test_broken_configurations(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigurationError, match=message):
        load_config(path)
