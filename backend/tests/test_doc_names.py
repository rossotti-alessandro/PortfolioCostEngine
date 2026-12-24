"""Readable document names (SC-8.39). SYNTHETIC inputs only."""

from pce.doc_names import name_parts


def doc(i, doc_type, institution=None, **profile):
    return {"id": i, "doc_type": doc_type, "profile": {"institution": institution, **profile}}


def fact(doc_id, kind, isin=None, label=""):
    return {"document_id": doc_id, "kind": kind, "isin": isin, "label": label}


def test_bank_documents_drop_the_legal_form_and_the_seat():
    names = name_parts(
        [doc(1, "tariff", "Bank Alpha (Synthetic) SA, Lugano (Switzerland)", as_of="2026-01-01")], []
    )
    assert names[1] == {"who": "Bank Alpha (Synthetic)", "type": "tariff", "date": "2026-01-01", "n": 1}


def test_product_documents_take_the_name_on_the_statement_then_the_isin():
    docs = [doc(1, "kid", "Issuer plc"), doc(2, "kid", "Issuer plc"), doc(3, "termsheet", "Issuer plc")]
    facts = [
        fact(9, "position", "ZZWLDIDX0014", "World Index ETF"),
        fact(1, "product_cost", "ZZWLDIDX0014", "Ongoing costs"),
        fact(2, "product_cost", "ZZOTHER00001", "Ongoing costs"),
    ]
    names = name_parts(docs, facts)
    assert [names[i]["who"] for i in (1, 2, 3)] == ["World Index ETF", "ZZOTHER00001", "Issuer"]


def test_documents_that_read_the_same_are_numbered_in_upload_order():
    docs = [doc(5, "cost_report", "Bank Beta AG"), doc(2, "cost_report", "Bank Beta AG")]
    names = name_parts(docs, [])
    assert (names[2]["n"], names[5]["n"]) == (1, 2)


def test_an_unread_document_has_no_invented_name():
    assert name_parts([doc(1, "unknown")], [])[1]["who"] is None
    assert name_parts([{"id": 1, "doc_type": "unknown", "profile": None}], [])[1]["date"] is None


def test_figures_typed_by_a_person_say_so():
    assert name_parts([doc(1, "cost_report", "Bank Beta", manual=True)], [])[1]["type"] == "manual"
