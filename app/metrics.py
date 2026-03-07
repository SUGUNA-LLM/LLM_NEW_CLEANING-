"""Prometheus metrics definitions for the tax-ai-pipeline.

Counters and histograms are instantiated at import time so that there is a
single global instance used by all services.  This prevents the duplicate
_timeseries_ warnings that occur when the same metric name is registered more
than once (e.g. when multiple ProcessingService instances are created during
unit tests or within a running server).

Other modules should import the specific metrics they need from this
module.  The /api/cleaning/metrics endpoint exports the current registry.
"""

from prometheus_client import Counter, Histogram, generate_latest

# document processing counts
TOTAL_PROCESSED = Counter(
    "total_processed",
    "Total number of documents successfully processed",
    namespace="tax_ai_pipeline",
)
DUPLICATES_SKIPPED = Counter(
    "duplicates_skipped",
    "Number of documents identified as duplicates and skipped",
    namespace="tax_ai_pipeline",
)
REVIEWED = Counter(
    "documents_reviewed",
    "Number of documents sent for manual review",
    namespace="tax_ai_pipeline",
)
FAILED_DOCS = Counter(
    "documents_failed",
    "Number of documents that failed processing",
    namespace="tax_ai_pipeline",
)

# histogram for end-to-end processing time
PROCESSING_TIME_SECONDS = Histogram(
    "processing_time_seconds",
    "Time taken to complete a full pipeline run (seconds)",
    namespace="tax_ai_pipeline",
)


def metrics_endpoint():
    """Return the latest metrics payload for /metrics router."""
    return generate_latest()
