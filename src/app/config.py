"""Typed configuration loader.

Loads `config/base.toml`, overlays `config/<env>.toml`, and merges
`config/indices.toml` and `config/risk.toml`. Every field is typed and every
field is required: a missing key or an out-of-range value raises `ConfigError`
with the offending path named. Nothing is defaulted silently.

What this module does not do: it does not read credentials, does not open an
LSEG session, and does not decide whether an environment is safe to run.
`rules.md` 1.9 owns the approval to trade live; this file only parses.
"""

from __future__ import annotations

import itertools
import tomllib
from datetime import time
from pathlib import Path
from typing import Annotated, Any, ClassVar, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

DEFAULT_CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"

ENVIRONMENTS = ("paper", "live")

Weekday = Literal["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "none"]

_Percent = Annotated[float, Field(gt=0, le=100)]
_Count = Annotated[int, Field(gt=0)]


class ConfigError(Exception):
    """A configuration file is missing, malformed, or out of range."""


class _Section(BaseModel):
    """Base for every config section: unknown keys are an error, not a shrug."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class AppSection(_Section):
    name: str = Field(min_length=1)
    timezone: str
    environment: Literal["paper", "live"]
    broker: str = Field(min_length=1)

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown IANA timezone {value!r}") from exc
        return value


class NewsSection(_Section):
    poll_interval_s: Annotated[int, Field(gt=0)]
    max_signal_age_s: Annotated[int, Field(gt=0)]
    max_quote_drift_pct: _Percent
    query_base: str = Field(min_length=1)


class RoutingSection(_Section):
    sector_enabled: bool


class SentimentSection(_Section):
    provider: Literal["lexicon", "llm"]


class SessionSection(_Section):
    health_check_interval_s: Annotated[int, Field(gt=0)]
    call_timeout_s: Annotated[int, Field(gt=0)]
    reconnect_backoff_s: Annotated[list[Annotated[int, Field(gt=0)]], Field(min_length=1)]

    @field_validator("reconnect_backoff_s")
    @classmethod
    def _monotonic(cls, value: list[int]) -> list[int]:
        if any(later < earlier for earlier, later in itertools.pairwise(value)):
            raise ValueError("reconnect_backoff_s must be non-decreasing")
        return value


class MarketSection(_Section):
    pre_open_time: time
    report_time: time
    open_time: time
    last_entry_time: time
    square_off_time: time
    close_time: time

    @model_validator(mode="after")
    def _ordered(self) -> MarketSection:
        if not (
            self.pre_open_time
            < self.report_time
            < self.open_time
            < self.last_entry_time
            < self.square_off_time
            < self.close_time
        ):
            raise ValueError(
                "times must satisfy pre_open_time < report_time < open_time "
                "< last_entry_time < square_off_time < close_time"
            )
        return self


class StaticConstituent(_Section):
    """One verified index constituent with resolved identifiers."""

    security_code: str = Field(min_length=1)
    isin: str = Field(min_length=1)
    name: str = Field(min_length=1)
    weight: Annotated[float, Field(gt=0, le=100)]
    ric: str = Field(min_length=1)
    discovery_permid: str = Field(min_length=1)
    oa_permid: str = Field(min_length=1)


class StaticConstituentSet(_Section):
    """Provenance and verified rows for an exchange-published static list."""

    source: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    as_of: str = Field(min_length=1)
    last_verified: str = Field(min_length=1)
    constituents: Annotated[list[StaticConstituent], Field(min_length=1)]


class IndexSpec(_Section):
    ric: str = Field(min_length=1)
    chain: str = Field(min_length=1)
    lot_size: _Count
    weekly: Weekday
    tradable: bool
    shadow: bool
    constituents_available: bool | None = None
    static_constituents: StaticConstituentSet | None = None

    @field_validator("ric")
    @classmethod
    def _index_ric(cls, value: str) -> str:
        if not value.startswith("."):
            raise ValueError(f"index RIC must start with '.', got {value!r}")
        return value

    @field_validator("chain")
    @classmethod
    def _chain_ric(cls, value: str) -> str:
        if not value.startswith("0#"):
            raise ValueError(f"chain must start with '0#', got {value!r}")
        return value

    @model_validator(mode="after")
    def _one_role(self) -> IndexSpec:
        if self.tradable and self.shadow:
            raise ValueError("an index cannot be both tradable and shadow")
        return self


class RiskLimits(_Section):
    capital_inr: Annotated[float, Field(gt=0)]
    risk_per_trade_pct: _Percent
    max_premium_per_trade_pct: _Percent
    max_concurrent_positions: _Count
    max_positions_per_cluster: _Count
    max_trades_per_day: _Count
    daily_loss_halt_pct: _Percent
    consecutive_loss_halt: _Count
    consecutive_reject_halt: _Count

    @model_validator(mode="after")
    def _cluster_within_book(self) -> RiskLimits:
        if self.max_positions_per_cluster > self.max_concurrent_positions:
            raise ValueError(
                "max_positions_per_cluster cannot exceed max_concurrent_positions"
            )
        return self


class RiskStops(_Section):
    premium_stop_pct: _Percent
    premium_backstop_pct: _Percent
    target_pct: _Percent
    partial_target_pct: _Percent
    time_stop_min: _Count

    @model_validator(mode="after")
    def _levels_ordered(self) -> RiskStops:
        if self.premium_backstop_pct <= self.premium_stop_pct:
            raise ValueError("premium_backstop_pct must be above premium_stop_pct")
        if self.partial_target_pct >= self.target_pct:
            raise ValueError("partial_target_pct must be below target_pct")
        return self


class RiskFeed(_Section):
    stale_block_s: Annotated[int, Field(gt=0)]
    stale_flatten_s: Annotated[int, Field(gt=0)]

    @model_validator(mode="after")
    def _flatten_after_block(self) -> RiskFeed:
        if self.stale_flatten_s <= self.stale_block_s:
            raise ValueError("stale_flatten_s must be greater than stale_block_s")
        return self


class RiskVix(_Section):
    band_1: Annotated[float, Field(gt=0)]
    band_2: Annotated[float, Field(gt=0)]
    band_3: Annotated[float, Field(gt=0)]
    size_multiplier: Annotated[
        list[Annotated[float, Field(ge=0, le=1)]], Field(min_length=4, max_length=4)
    ]

    @model_validator(mode="after")
    def _bands_ordered(self) -> RiskVix:
        if not self.band_1 < self.band_2 < self.band_3:
            raise ValueError("vix bands must satisfy band_1 < band_2 < band_3")
        return self


class RiskConfig(_Section):
    limits: RiskLimits
    stops: RiskStops
    feed: RiskFeed
    vix: RiskVix


class _KeyedTomlSource(TomlConfigSettingsSource):
    """Read one TOML file and nest its top-level tables under a single key.

    `config/risk.toml` is written as `[limits]`, `[stops]`, `[feed]`, `[vix]`
    so it reads as a risk book, while the model keeps those four together as
    `risk.limits`, `risk.stops` and so on. Wrapping once here keeps the file
    readable and the model grouped.
    """

    def __init__(self, settings_cls: type[BaseSettings], toml_file: Path, key: str) -> None:
        super().__init__(settings_cls, toml_file=toml_file)
        self._key = key

    def __call__(self) -> dict[str, Any]:
        data = super().__call__()
        return {self._key: data} if data else {}


class AppConfig(BaseSettings):
    """The whole configuration, validated.

    Instances are frozen. Call `load_config` rather than constructing this class
    directly, so the TOML sources and the environment overlay are applied.
    """

    model_config = SettingsConfigDict(
        env_prefix="LSEG_",
        env_nested_delimiter="__",
        extra="forbid",
        frozen=True,
    )

    app: AppSection
    news: NewsSection
    routing: RoutingSection
    sentiment: SentimentSection
    session: SessionSection
    market: MarketSection
    indices: Annotated[dict[str, IndexSpec], Field(min_length=1)]
    risk: RiskConfig

    # Set on the bound subclass that `load_config` builds for one call. A
    # ClassVar, not a field, so it never appears in the model schema.
    _config_dir: ClassVar[Path] = DEFAULT_CONFIG_DIR
    _env_name: ClassVar[str] = "paper"

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Order matters: the first source wins on a key it provides.

        OS environment beats files, so CI or a shell can override without
        editing a tracked file. The environment TOML beats base.toml.
        `.env` is deliberately absent: credentials are Stage 3's problem and
        must not end up in a frozen config object that gets logged.
        """
        directory = settings_cls._config_dir
        env_name = settings_cls._env_name
        return (
            init_settings,
            env_settings,
            TomlConfigSettingsSource(settings_cls, toml_file=directory / f"{env_name}.toml"),
            _KeyedTomlSource(settings_cls, directory / "risk.toml", "risk"),
            TomlConfigSettingsSource(settings_cls, toml_file=directory / "indices.toml"),
            TomlConfigSettingsSource(settings_cls, toml_file=directory / "base.toml"),
        )


def _require_files(directory: Path, env: str) -> None:
    if env not in ENVIRONMENTS:
        allowed = ", ".join(ENVIRONMENTS)
        raise ConfigError(f"unknown environment {env!r}. Known environments: {allowed}")
    if not directory.is_dir():
        raise ConfigError(f"config directory not found: {directory}")
    for name in ("base.toml", f"{env}.toml", "indices.toml", "risk.toml"):
        path = directory / name
        if not path.is_file():
            raise ConfigError(f"missing config file: {path}")


def _format_validation_error(exc: ValidationError, env: str) -> str:
    lines = [f"config validation failed for environment {env!r}:"]
    for error in exc.errors():
        where = ".".join(str(part) for part in error["loc"]) or "<root>"
        lines.append(f"  {where}: {error['msg']}")
    return "\n".join(lines)


def load_config(env: str, *, config_dir: Path | None = None) -> AppConfig:
    """Load and validate the configuration for one environment.

    Args:
        env: `"paper"` or `"live"`. Anything else is an error, not a fallback.
        config_dir: directory holding the TOML files. Defaults to the repo's
            `config/`. Tests pass a temporary copy so they never depend on the
            working tree.

    Raises:
        ConfigError: a file is missing, the TOML is malformed, or a value fails
            validation. The message names the file or the dotted field path.
    """
    directory = Path(config_dir) if config_dir is not None else DEFAULT_CONFIG_DIR
    _require_files(directory, env)

    bound = type(
        f"AppConfig_{env}",
        (AppConfig,),
        {"_config_dir": directory, "_env_name": env},
    )
    try:
        return bound()
    except ValidationError as exc:
        raise ConfigError(_format_validation_error(exc, env)) from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"malformed TOML in {directory}: {exc}") from exc
    except FileNotFoundError as exc:
        raise ConfigError(f"missing config file: {exc.filename}") from exc
