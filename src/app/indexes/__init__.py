"""Index-group support for implemented Stage 7 groups.

Stage 7A added NIFTY enrichment, a typed RSI boundary and a labelled option
chain. Stage 7B added BANKNIFTY. Stage 7C adds FINNIFTY. SENSEX is not
implemented, and none of these modules places an order or calls a broker.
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
)
from .finnifty import FinniftyChainAdapter, FinniftyConfigError, validate_finnifty_config
from .nifty import NiftyChainAdapter, NiftyConfigError, validate_nifty_config
from .rsi import FixtureRsiProvider, RsiProvider, RsiSnapshot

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
    "validate_banknifty_config",
    "validate_finnifty_config",
    "validate_nifty_config",
]
