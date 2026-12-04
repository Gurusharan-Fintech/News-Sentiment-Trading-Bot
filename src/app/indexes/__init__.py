"""Index-group support for implemented Stage 7 groups.

Stage 7A added NIFTY enrichment, a typed RSI boundary and a labelled option
chain. Stage 7B added BANKNIFTY. Stage 7C added FINNIFTY. Stage 7D adds SENSEX
in shadow mode from a verified static constituent list. None of these modules
places an order or calls a broker.
"""

from .banknifty import BankniftyChainAdapter, BankniftyConfigError, validate_banknifty_config
from .enrichment import (
    BankniftyEnricher,
    EnrichedStory,
    EnrichmentError,
    EnrichmentResult,
    FinniftyEnricher,
    IndexEnricher,
    NiftyEnricher,
    SensexEnricher,
)
from .finnifty import FinniftyChainAdapter, FinniftyConfigError, validate_finnifty_config
from .nifty import NiftyChainAdapter, NiftyConfigError, validate_nifty_config
from .rsi import FixtureRsiProvider, RsiProvider, RsiSnapshot
from .sensex import (
    SensexChainAdapter,
    SensexConfigError,
    SensexShadowDecision,
    sync_static_constituents,
    validate_sensex_config,
)

__all__ = [
    "BankniftyChainAdapter",
    "BankniftyConfigError",
    "BankniftyEnricher",
    "EnrichedStory",
    "EnrichmentError",
    "EnrichmentResult",
    "FinniftyChainAdapter",
    "FinniftyConfigError",
    "FinniftyEnricher",
    "FixtureRsiProvider",
    "IndexEnricher",
    "NiftyChainAdapter",
    "NiftyConfigError",
    "NiftyEnricher",
    "RsiProvider",
    "RsiSnapshot",
    "SensexChainAdapter",
    "SensexConfigError",
    "SensexEnricher",
    "SensexShadowDecision",
    "sync_static_constituents",
    "validate_banknifty_config",
    "validate_finnifty_config",
    "validate_nifty_config",
    "validate_sensex_config",
]
