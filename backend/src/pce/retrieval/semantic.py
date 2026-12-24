"""Local text models for document search (SC-21.4): an embedding model and a reranker, run with onnxruntime.

A model is a folder with ``model.onnx``, ``tokenizer.json`` and, for an embedding model, ``pool.json``
(its published pooling config). Folders are installed at image build and never fetched at run time; text goes
into this process only.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

BATCH = 8  # 32 is no faster and needs 0.7 GB more at peak
MAX_TOKENS = 192  # a line, its neighbours and the document title fit; longer text is cut


class _Model:
    def __init__(self, folder: Path) -> None:
        import onnxruntime as ort  # loaded only when used: about 40 MB
        from tokenizers import Tokenizer

        self.tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tok.enable_truncation(MAX_TOKENS)
        cfg = json.loads((folder / "config.json").read_text())
        pad = cfg.get("pad_token_id") or 0
        self.tok.enable_padding(pad_id=pad, pad_token=self.tok.id_to_token(pad))
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        opts.enable_cpu_mem_arena = False  # give memory back after each batch
        self.session = ort.InferenceSession(
            str(folder / "model.onnx"), opts, providers=["CPUExecutionProvider"]
        )
        self.inputs = {i.name for i in self.session.get_inputs()}
        self.outputs = [o.name for o in self.session.get_outputs()]

    def _run(self, texts: list, output: str) -> tuple[np.ndarray, np.ndarray]:
        enc = self.tok.encode_batch(texts)
        feed = {
            "input_ids": np.array([e.ids for e in enc], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64),
            "token_type_ids": np.array([e.type_ids for e in enc], dtype=np.int64),
        }
        out = self.session.run([output], {k: v for k, v in feed.items() if k in self.inputs})[0]
        return out, feed["attention_mask"]

    def _batches(self, texts: list, size: int):
        """Similar lengths together, so padding is not computed; yields (positions, batch)."""
        order = sorted(range(len(texts)), key=lambda i: -len(str(texts[i])))
        for i in range(0, len(order), size):
            yield order[i : i + size], [texts[j] for j in order[i : i + size]]


class Encoder(_Model):
    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        pool = folder / "pool.json"
        self.mean = pool.is_file() and json.loads(pool.read_text()).get("pooling_mode_mean_tokens", False)
        # some exports pool inside the graph; the others return one vector per token
        self.output = "sentence_embedding" if "sentence_embedding" in self.outputs else self.outputs[0]

    def encode(self, texts: list[str]) -> np.ndarray:
        """One unit vector per text, so a dot product is the cosine similarity."""
        out: list[np.ndarray | None] = [None] * len(texts)
        for at, batch in self._batches(texts, BATCH):
            v, mask = self._run(batch, self.output)
            if v.ndim == 3:
                m = mask[..., None]
                v = (v * m).sum(1) / m.sum(1) if self.mean else v[:, 0]
            v = v / np.linalg.norm(v, axis=1, keepdims=True)
            for i, x in zip(at, v, strict=True):
                out[i] = x.astype(np.float32)
        return np.stack(out)


class Reranker(_Model):
    def scores(self, question: str, texts: list[str]) -> list[float]:
        """How well each text answers the question, 0 to 1."""
        out = [0.0] * len(texts)
        for at, batch in self._batches([(question, t) for t in texts], BATCH):
            logits, _ = self._run(batch, self.outputs[0])
            for i, x in zip(at, logits[:, 0], strict=True):
                out[i] = float(1 / (1 + np.exp(-x)))
        return out
