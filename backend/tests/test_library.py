"""The library says a document type is read only when a reader exists for it (SC-8.48)."""

import os
import tempfile

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

from pce.api import taxonomy
from pce.extraction.models import READS, DocType
from pce.extraction.parsers import PARSERS


def test_library_status_follows_the_readers():
    assert set(PARSERS) | {DocType.TAX_STATEMENT} == set(READS) == set(DocType) - {DocType.UNKNOWN}
    rows = taxonomy()["document_types"]
    codes = {code for group in READS.values() for code in group}
    assert codes <= {r["document_type"] for r in rows}
    assert {r["document_type"] for r in rows if r["parser"]} == codes
