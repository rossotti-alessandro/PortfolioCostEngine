"""SC-17.19: the local vision-model runner keeps only figures."""

from pce.evaluation.factory import local_vlm


def test_parse_keeps_figures_once_and_drops_text():
    text = "Costi di ingresso | 0,00%\nCosti di uscita | N/A\nCosti di ingresso | 0,00%\nnoise\n| 5%\n"
    assert local_vlm.parse(text) == [{"label": "Costi di ingresso", "value": "0,00%"}]
