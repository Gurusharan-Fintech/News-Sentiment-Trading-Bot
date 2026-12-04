"""The Stage 2 gate assertions on configuration.

Each test names the behaviour it protects. If one of these fails, either a
config file drifted from the verified values in `rules.md` or the loader started
defaulting something it should have rejected.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import ConfigError, load_config

TRADABLE_INDICES = ["nifty", "banknifty", "finnifty"]
SHADOW_INDICES = ["sensex"]


def _edit(path: Path, old: str, new: str) -> None:
    """Replace one exact string in a config file, or fail the test."""
    text = path.read_text(encoding="utf-8")
    assert old in text, f"expected to find {old!r} in {path.name}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_paper_environment_loads(paper_config) -> None:
    assert paper_config.app.environment == "paper"
    assert paper_config.app.broker == "dhan_sandbox"


def test_timezone_is_ist(paper_config) -> None:
    assert paper_config.app.timezone == "Asia/Kolkata"


def test_nifty_contract_facts(paper_config) -> None:
    nifty = paper_config.indices["nifty"]
    assert nifty.ric == ".NSEI"
    assert nifty.chain == "0#.NSEI"
    assert nifty.lot_size == 65
    assert nifty.tradable is True
    assert nifty.shadow is False


@pytest.mark.parametrize("name", TRADABLE_INDICES)
def test_forward_test_groups_are_tradable(paper_config, name: str) -> None:
    spec = paper_config.indices[name]
    assert spec.tradable is True
    assert spec.shadow is False


@pytest.mark.parametrize("name", SHADOW_INDICES)
def test_sensex_is_shadow_only(paper_config, name: str) -> None:
    spec = paper_config.indices[name]
    assert spec.tradable is False
    assert spec.shadow is True


def test_sensex_constituents_are_verified_and_available(paper_config) -> None:
    spec = paper_config.indices["sensex"]
    assert spec.constituents_available is True
    assert spec.static_constituents is not None
    assert len(spec.static_constituents.constituents) == 30


def test_capital_and_position_limits(paper_config) -> None:
    limits = paper_config.risk.limits
    assert limits.capital_inr == 1500000
    assert limits.max_concurrent_positions == 2
    assert limits.max_positions_per_cluster == 1


def test_live_environment_loads_but_is_not_authorised(live_config) -> None:
    """Loading live config is not approval to trade live (rules.md 1.9)."""
    assert live_config.app.environment == "live"
    assert live_config.app.broker == "dhan"


def test_missing_key_raises_instead_of_defaulting(config_dir: Path) -> None:
    _edit(config_dir / "risk.toml", "max_concurrent_positions = 2\n", "")
    with pytest.raises(ConfigError, match="max_concurrent_positions"):
        load_config("paper", config_dir=config_dir)


def test_out_of_range_value_raises(config_dir: Path) -> None:
    _edit(config_dir / "risk.toml", "capital_inr = 1500000", "capital_inr = 0")
    with pytest.raises(ConfigError, match="capital_inr"):
        load_config("paper", config_dir=config_dir)


def test_inconsistent_stops_raise(config_dir: Path) -> None:
    _edit(config_dir / "risk.toml", "premium_backstop_pct = 40.0", "premium_backstop_pct = 30.0")
    with pytest.raises(ConfigError, match="premium_backstop_pct"):
        load_config("paper", config_dir=config_dir)


def test_market_times_out_of_order_raise(config_dir: Path) -> None:
    _edit(config_dir / "base.toml", 'square_off_time = "15:12"', 'square_off_time = "14:00"')
    with pytest.raises(ConfigError, match="square_off_time"):
        load_config("paper", config_dir=config_dir)


def test_missing_environment_file_raises(config_dir: Path) -> None:
    (config_dir / "live.toml").unlink()
    with pytest.raises(ConfigError, match="live.toml"):
        load_config("live", config_dir=config_dir)


def test_unknown_environment_raises(config_dir: Path) -> None:
    with pytest.raises(ConfigError, match="unknown environment"):
        load_config("sandbox", config_dir=config_dir)


def test_missing_config_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="config directory not found"):
        load_config("paper", config_dir=tmp_path / "nowhere")
