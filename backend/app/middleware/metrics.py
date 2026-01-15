"""
Prometheus Metrics

Exposes metrics for monitoring and alerting.
"""

from prometheus_fastapi_instrumentator import Instrumentator, metrics
from prometheus_client import Counter, Histogram, Gauge

# Custom metrics
SLOT_BOOKINGS = Counter(
    "secureslot_slot_bookings_total",
    "Total number of slot bookings",
    ["status"]  # success, failed, validation_error
)

SESSION_ACTIVATIONS = Counter(
    "secureslot_session_activations_total",
    "Total number of session activations",
    ["status"]  # success, failed
)

SESSION_REVOCATIONS = Counter(
    "secureslot_session_revocations_total",
    "Total number of session revocations",
    ["reason"]  # expired, admin, system
)

ACTIVE_SESSIONS = Gauge(
    "secureslot_active_sessions",
    "Current number of active VPN sessions"
)

WIREGUARD_PEERS = Gauge(
    "secureslot_wireguard_peers",
    "Current number of WireGuard peers"
)

SCHEDULER_JOB_DURATION = Histogram(
    "secureslot_scheduler_job_duration_seconds",
    "Duration of scheduler job execution",
    ["job_name"]
)

RECONCILIATION_DRIFT = Counter(
    "secureslot_reconciliation_drift_total",
    "Number of drifts detected during reconciliation",
    ["type"]  # peer_removed, peer_added
)


def setup_metrics(app):
    """Configure Prometheus metrics on the FastAPI app."""
    instrumentator = Instrumentator(
        should_group_status_codes=True,
        should_ignore_untemplated=True,
        should_respect_env_var=True,
        should_instrument_requests_inprogress=True,
        excluded_handlers=["/health", "/metrics"],
        inprogress_name="secureslot_requests_inprogress",
        inprogress_labels=True,
    )
    
    # Add default metrics
    instrumentator.add(
        metrics.default(
            metric_namespace="secureslot",
            metric_subsystem="http",
        )
    )
    
    # Add latency histogram
    instrumentator.add(
        metrics.latency(
            metric_namespace="secureslot",
            metric_subsystem="http",
        )
    )
    
    # Add request size
    instrumentator.add(
        metrics.request_size(
            metric_namespace="secureslot",
            metric_subsystem="http",
        )
    )
    
    # Add response size
    instrumentator.add(
        metrics.response_size(
            metric_namespace="secureslot",
            metric_subsystem="http",
        )
    )
    
    # Instrument and expose
    instrumentator.instrument(app)
    instrumentator.expose(app, endpoint="/metrics", include_in_schema=False)
    
    return instrumentator
