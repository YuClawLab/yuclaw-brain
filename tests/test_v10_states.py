"""R03-10 T9-B: failure states say what is unavailable and the next action — a failed/timed-out recalculation is not
reported as "LibreOffice missing"; a package missing a listed component is refused as PACKAGE_INCOMPLETE (not a raw error)."""
import io
import zipfile

import pytest

from v9.delta import package as PK, workbook_view as WV
from v9.delta.contracts import DeltaRefusal


def test_recalc_text_distinguishes_missing_from_failed():
    skipped = {"check": {"status": "SKIPPED"}, "recalc": {"status": "SKIPPED", "reason": "LibreOffice not installed", "recalc_state": "NOT_RECALCULATED"}}
    failed = {"check": {"status": "FAILED"}, "recalc": {"status": "FAILED", "reason": "LibreOffice did not finish within 180 s", "recalc_state": "NOT_RECALCULATED"}}
    assert "not available" in WV.recalc_text(skipped, "en") and "pas disponible" in WV.recalc_text(skipped, "fr")
    en, fr = WV.recalc_text(failed, "en"), WV.recalc_text(failed, "fr")
    assert "did not finish within 180 s" in en and "not available" not in en and "NOT confirmed" in en
    assert "did not finish within 180 s" in fr and "PAS confirmés" in fr


def test_package_missing_listed_component_is_refused_explicitly():
    man = {"schema": PK.SCHEMA, "reader_min": PK.SCHEMA, "engines": PK.ENGINES, "components": {"stress.json": {"schema": PK.COMPONENTS_BY_VERSION[PK.SCHEMA]["stress.json"], "sha256": "0" * 64}}}
    bio = io.BytesIO(); z = zipfile.ZipFile(bio, "w"); z.writestr("MANIFEST.json", __import__("json").dumps(man)); z.close()
    with pytest.raises(DeltaRefusal) as ei:
        PK.open_package(bio.getvalue())
    assert ei.value.code == "PACKAGE_INCOMPLETE" and "stress.json" in str(ei.value)
