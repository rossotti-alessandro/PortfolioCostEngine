"""Run-in titles over a paragraph that states the price. SYNTHETIC lines.

A schedule of maximum fees prints each service as a title that opens in capitals and runs on in lower case
("MERCADOS DE DERIVADOS. - Compra o venta de futuros sobre Renta / Variable."), set apart from the sentence
under it that gives the commission. The whole title, both lines, heads the figures of that sentence.
"""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _line(y: float, text: str, x: float = 77.0) -> Line:
    return Line(1, [Cell(text, (x, y, x + 4.4 * len(text), y + 8), size=9.0)], "pdfplumber-text")


PRICE = "Se aplicará una comisión del 0,5% con un mínimo de 10 euros por la conversión de la divisa, para"


def _page() -> list[PageInfo]:
    lines = [
        _line(20, "SYNTHETIC FOLLETO DE TARIFAS MÁXIMAS"),
        _line(60, "MERCADOS DE DERIVADOS EXTRANJEROS. - Compra o venta de futuros financieros sobre Renta"),
        _line(70, "Variable.", 57.0),
        _line(90, PRICE),
        _line(100, "las operaciones que no liquiden en euros."),
        _line(130, "MERCADOS DE DERIVADOS EXTRANJEROS. - Ejercicio anticipado de opciones sobre renta fija"),
        _line(150, PRICE.replace("0,5%", "0,6%").replace("10 euros", "12 euros")),
        _line(160, "las operaciones que no liquiden en euros."),
        _line(190, "OTRAS OPERACIONES EN MERCADOS EXTRANJEROS. - Liquidación de compras o ventas"),
        _line(200, "de valores o derechos sobre órdenes no cursadas a la entidad.", 57.0),
        _line(220, PRICE.replace("0,5%", "0,7%").replace("10 euros", "14 euros")),
        _line(230, "las operaciones que no liquiden en euros."),
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_run_in_title_heads_the_figures_of_its_paragraph() -> None:
    got = {f.value: f.label for f in find_fees(_page())}
    assert "futuros financieros sobre Renta Variable" in got["0.5"]
    assert "futuros financieros sobre Renta Variable" in got["10"]
    assert "Ejercicio anticipado de opciones" in got["0.6"]
    assert "Ejercicio anticipado de opciones" in got["12"]
    assert "Liquidación de compras o ventas de valores" in got["0.7"]
    assert "Ejercicio anticipado" not in got["0.7"]
