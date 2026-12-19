"""SC-17.19: the local vision-model runner only talks to this machine and keeps only figures."""

import pytest

from pce.evaluation.factory import local_vlm


@pytest.mark.parametrize("url", ["http://127.0.0.1:8091", "http://localhost:1/", "http://[::1]:9"])
def test_loopback_urls_are_accepted(url):
    assert local_vlm.check_url(url)


@pytest.mark.parametrize(
    "url", ["https://api.example.com", "http://10.0.0.5:8091", "http://127.0.0.1.evil.io"]
)
def test_any_other_host_is_refused(url):
    with pytest.raises(local_vlm.NotLoopback):
        local_vlm.check_url(url)


def test_parse_keeps_figures_once_and_drops_text():
    text = "Costi di ingresso | 0,00%\nCosti di uscita | N/A\nCosti di ingresso | 0,00%\nnoise\n| 5%\n"
    assert local_vlm.parse(text) == [{"label": "Costi di ingresso", "value": "0,00%"}]
