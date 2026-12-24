"""HC-SDK-012: FIT import is deferred until FIT redistribution rights are resolved (L-04).

The SDK recognises a FIT file by its public header signature and refuses it with a typed, value-free error;
no FIT decoder, encoder or FIT-profile-derived tables ship in this distribution.
"""

import importlib.util
from pathlib import Path

import pytest

from koras_health_connect.core.errors import UnsupportedFormatError
from koras_health_connect.file_import import import_file
from koras_health_connect.file_import.base import ImportFormat, sniff_format
from koras_health_connect.privacy.source_policy import SourceStatus, builtin_policies
from tests.support.factories import ctx

pytestmark = pytest.mark.feature("HC-SDK-012")
# A 14-byte header with the ".FIT" signature followed by padding: enough to be recognised, nothing decodable.
HEADER_ONLY = bytes([14, 0x10]) + b"\x00" * 6 + b".FIT" + b"\x00" * 6


def test_fit_files_are_recognised_and_refused_with_a_typed_error():
    assert sniff_format(HEADER_ONLY) is ImportFormat.FIT
    with pytest.raises(UnsupportedFormatError) as err:
        import_file(ctx(source="file.fit"), data=HEADER_ONLY)
    assert err.value.code == "HC-VAL-003" and err.value.details == {"reason": "fit_licence_pending"}


def test_file_fit_source_policy_is_disabled():
    policy = next(p for p in builtin_policies() if p.source_id == "file.fit")
    assert policy.status is SourceStatus.DISABLED and not policy.usable


def test_no_fit_implementation_ships():
    assert importlib.util.find_spec("koras_health_connect.file_import.fit") is None
    assert importlib.util.find_spec("koras_health_connect.testing.fit_writer") is None
    src = Path(__file__).resolve().parents[3] / "src" / "koras_health_connect"
    assert not any("fit" in p.stem.lower() for p in src.rglob("*.py") if p.stem != "__init__")
