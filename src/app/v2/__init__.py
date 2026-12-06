"""V2 sentiment-only active path.

This package exports the four-agent registry and deterministic session runner.
It does not contain historical Stage 5 to Stage 8 architecture.
"""

from .core import (
    ACTIVE_AGENTS,
    ACTIVE_INDEXES,
    ANALYZER_VERSION,
    ExecutionReport,
    IndexSentimentAgent,
    IndexSummary,
    LatencyRecord,
    LocalSentimentAnalyzer,
    MainAgent,
    RoutedStoryInput,
    StorySentiment,
    V2Config,
    VerificationResult,
    build_registry,
    canonical,
    content_id,
    load_v2_config,
    run_session,
)

__all__ = [
    "ACTIVE_AGENTS",
    "ACTIVE_INDEXES",
    "ANALYZER_VERSION",
    "ExecutionReport",
    "IndexSentimentAgent",
    "IndexSummary",
    "LatencyRecord",
    "LocalSentimentAnalyzer",
    "MainAgent",
    "RoutedStoryInput",
    "StorySentiment",
    "V2Config",
    "VerificationResult",
    "build_registry",
    "canonical",
    "content_id",
    "load_v2_config",
    "run_session",
]
