"""SC-11.5: every outbound call goes through pce.egress. Identifiers below are SYNTHETIC textbook examples."""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest

from pce import egress

sent: list[httpx.Request] = []


def _client() -> httpx.Client:
    sent.clear()
    return egress.client(
        transport=httpx.MockTransport(lambda r: sent.append(r) or httpx.Response(200, json={}))
    )


def test_isin_lookup_to_an_allowed_host_goes_out() -> None:
    with _client() as c:
        assert (
            c.post(
                "https://api.openfigi.com/v3/mapping", json=[{"idType": "ID_ISIN", "idValue": "IE00B4L5Y983"}]
            ).status_code
            == 200
        )
    assert len(sent) == 1


def test_unknown_host_is_refused_before_sending() -> None:
    with _client() as c, pytest.raises(egress.EgressBlocked):
        c.get("https://example.com/upload")
    assert sent == []


@pytest.mark.parametrize(
    "payload",
    [
        {"q": "IBAN CH93 0076 2011 6238 5295 7"},
        {"note": "Konto-Nr. 123456-78"},
        {"mail": "mario.rossi@example.ch"},
    ],
)
def test_personal_data_in_the_body_is_refused(payload: dict) -> None:
    with _client() as c, pytest.raises(egress.EgressBlocked, match="personal data"):
        c.post("https://api.openfigi.com/v3/mapping", json=payload)
    assert sent == []


def test_personal_data_in_the_url_is_refused() -> None:
    with _client() as c, pytest.raises(egress.EgressBlocked):
        c.get("https://data-api.ecb.europa.eu/service/data", params={"q": "CH9300762011623852957"})
    assert sent == []


def test_a_block_reads_as_offline_to_callers() -> None:
    """Callers catch httpx.HTTPError and leave the figure unknown; a block must take the same path."""
    assert issubclass(egress.EgressBlocked, httpx.HTTPError)


def test_no_module_calls_out_except_through_egress() -> None:
    src = Path(egress.__file__).parent
    # the demo corpus fetch downloads public PDFs at build time; evaluation code runs in the lab, not the app
    exempt = {"egress.py", "demo/public_corpus.py"}
    pattern = re.compile(r"httpx\.(Async)?Client\(|urlopen\(|requests\.(get|post)\(")
    offenders = [
        str(p.relative_to(src))
        for p in src.rglob("*.py")
        if str(p.relative_to(src)) not in exempt
        and not str(p.relative_to(src)).startswith("evaluation/")
        and pattern.search(p.read_text())
    ]
    assert offenders == []
