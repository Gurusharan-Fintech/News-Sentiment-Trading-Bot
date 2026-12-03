"""NIFTY-only index-group support.

Stage 7A adds enrichment, a typed RSI boundary and a labelled option-chain
fixture here. It does not add BANKNIFTY, FINNIFTY or SENSEX behaviour, and none
of these modules places an order or calls a broker.
"""

from .banknifty import BankniftyChainAdapter, BankniftyConfigError, validate_banknifty_config
from .enrichment import (
    BankniftyEnricher,
    EnrichedStory,
    EnrichmentError,
    EnrichmentResult,
    IndexEnricher,
    NiftyEnricher,
)
from .nifty import NiftyChainAdapter, NiftyConfigError, validate_nifty_config
from .rsi import FixtureRsiProvider, RsiProvider, RsiSnapshot

__all__ = [
    "BankniftyChainAdapter",
    "BankniftyConfigError",
    "BankniftyEnricher",
    "EnrichedStory",
    "EnrichmentError",
    "EnrichmentResult",
    "FixtureRsiProvider",
    "IndexEnricher",
    "NiftyChainAdapter",
    "NiftyConfigError",
    "NiftyEnricher",
    "RsiProvider",
    "RsiSnapshot",
    "validate_banknifty_config",
    "validate_nifty_config",
]
