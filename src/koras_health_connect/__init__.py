"""KORAS Health Connect SDK — public API.

Everything listed in ``__all__`` is the supported public surface (HC-SDK-085/091/095). Names not
exported here (including underscore-prefixed members) may change without notice.

Quick start (synthetic, offline)::

    from koras_health_connect import HealthConnect, RequestContext, Purpose, Destination, ReadQuery, DataCategory
    from koras_health_connect.providers.synthetic import SyntheticProviderAdapter

    sdk, verifier = HealthConnect.synthetic()
    sdk.register_adapter(SyntheticProviderAdapter())
"""

from koras_health_connect._version import __version__
from koras_health_connect.abstractions.adapter import (
    AdapterDescriptor,
    AuthorizedReadRequest,
    Capability,
    OpaqueCursor,
    ProviderAdapter,
    ReadQuery,
    SourceKind,
    SyncPage,
)
from koras_health_connect.abstractions.contracts import (
    ADAPTER_CONTRACT_VERSION,
    SCHEMA_VERSION,
    DataCategory,
    Destination,
    Operation,
    OperationOutcome,
    Purpose,
    RecordScope,
    RequestContext,
)
from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.clock import Clock, FixedClock, SystemClock
from koras_health_connect.core.config import FileLimits, RetrySettings, SDKConfig, SdkMode
from koras_health_connect.core.errors import (
    ERROR_CODES,
    AuthorizationError,
    ConfigurationError,
    ContractValidationError,
    ErrorCategory,
    HealthConnectError,
    IntegrityError,
    LimitExceededError,
    OperationCancelledError,
    PolicyDeniedError,
    RateLimitedError,
    TransientError,
)
from koras_health_connect.core.extensions import register_extension
from koras_health_connect.core.versioning import version_info
from koras_health_connect.file_import import ImportFormat, ImportResult, import_file
from koras_health_connect.file_import.tabular import ColumnMapping, ColumnSpec
from koras_health_connect.models import (
    ActivityRecord,
    AnyRecord,
    BodyMeasurement,
    CanonicalRecord,
    MeasuredValue,
    PerformanceRecord,
    SleepSession,
    SportType,
    WellnessMetric,
    WellnessObservation,
    WorkoutRecord,
    measure,
    parse_record,
)
from koras_health_connect.privacy.ai_disclosure import AIDisclosureDecision, AIDisclosureGate
from koras_health_connect.privacy.audit import AuditEvent, AuditSink, InMemoryAuditSink
from koras_health_connect.privacy.consent import ConsentGrant, ConsentStore, GrantVerifier, HmacGrantVerifier
from koras_health_connect.privacy.deletion import DeletionCoordinator, DeletionReceipt
from koras_health_connect.privacy.engine import AccessDecision, PolicyEngine
from koras_health_connect.privacy.portability import Exporter, ExportFormat
from koras_health_connect.privacy.source_policy import PolicyRegistry, SourcePolicy, SourceStatus
from koras_health_connect.synchronization.checkpoint import (
    Checkpoint,
    CheckpointStore,
    DurableAck,
    InMemoryCheckpointStore,
    InMemoryRecordSink,
    RecordBatch,
    RecordSink,
)
from koras_health_connect.synchronization.engine import SyncEngine, SyncMode, SyncResult, SyncRunStatus

__all__ = [
    "ADAPTER_CONTRACT_VERSION",
    "ERROR_CODES",
    "SCHEMA_VERSION",
    "AIDisclosureDecision",
    "AIDisclosureGate",
    "AccessDecision",
    "ActivityRecord",
    "AdapterDescriptor",
    "AnyRecord",
    "AuditEvent",
    "AuditSink",
    "AuthorizationError",
    "AuthorizedReadRequest",
    "BodyMeasurement",
    "CancellationToken",
    "CanonicalRecord",
    "Capability",
    "Checkpoint",
    "CheckpointStore",
    "Clock",
    "ColumnMapping",
    "ColumnSpec",
    "ConfigurationError",
    "ConsentGrant",
    "ConsentStore",
    "ContractValidationError",
    "DataCategory",
    "DeletionCoordinator",
    "DeletionReceipt",
    "Destination",
    "DurableAck",
    "ErrorCategory",
    "ExportFormat",
    "Exporter",
    "FileLimits",
    "FixedClock",
    "GrantVerifier",
    "HealthConnect",
    "HealthConnectError",
    "HmacGrantVerifier",
    "ImportFormat",
    "ImportResult",
    "InMemoryAuditSink",
    "InMemoryCheckpointStore",
    "InMemoryRecordSink",
    "IntegrityError",
    "LimitExceededError",
    "MeasuredValue",
    "OpaqueCursor",
    "Operation",
    "OperationCancelledError",
    "OperationOutcome",
    "PerformanceRecord",
    "PolicyDeniedError",
    "PolicyEngine",
    "PolicyRegistry",
    "ProviderAdapter",
    "Purpose",
    "RateLimitedError",
    "ReadQuery",
    "RecordBatch",
    "RecordScope",
    "RecordSink",
    "RequestContext",
    "RetrySettings",
    "SDKConfig",
    "SdkMode",
    "SleepSession",
    "SourceKind",
    "SourcePolicy",
    "SourceStatus",
    "SportType",
    "SyncEngine",
    "SyncMode",
    "SyncPage",
    "SyncResult",
    "SyncRunStatus",
    "SystemClock",
    "TransientError",
    "WellnessMetric",
    "WellnessObservation",
    "WorkoutRecord",
    "__version__",
    "import_file",
    "measure",
    "parse_record",
    "register_extension",
    "version_info",
]
