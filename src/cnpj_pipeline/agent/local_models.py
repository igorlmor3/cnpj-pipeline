"""Modelos de embedding e de reordenacao que rodam na maquina, em ONNX, via fastembed (extra `dense`).

    pip install -e ".[dense]"

Nada de API externa nem chave: o modelo e baixado uma vez para o cache do fastembed e roda em CPU.
Os vetores dos trechos ficam num cache em disco por modelo e por hash do texto, entao uma segunda
execucao so calcula os trechos que mudaram.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

DEFAULT_CACHE_DIR = Path("build/embeddings")


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class FastEmbedEmbedder:
    """Embedder do fastembed. Modelos da familia E5 recebem os prefixos "query: " e "passage: ",
    como pede o cartao do modelo; os demais recebem o texto como esta."""

    def __init__(
        self, name: str, *, cache_dir: Path | None = DEFAULT_CACHE_DIR, batch_size: int = 16
    ) -> None:
        from fastembed import TextEmbedding  # import tardio: o extra `dense` e opcional

        self.name = name
        self._model: Any = TextEmbedding(model_name=name)
        self._batch_size = batch_size
        self._e5 = "e5" in name.lower()
        self._cache_path = cache_dir / f"{_slug(name)}.json" if cache_dir else None
        self._cache: dict[str, list[float]] = {}
        if self._cache_path and self._cache_path.is_file():
            self._cache = json.loads(self._cache_path.read_text(encoding="utf-8"))

    def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[float(x) for x in v] for v in self._model.embed(list(texts), batch_size=self._batch_size)]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        prepared = [f"passage: {t}" if self._e5 else t for t in texts]
        missing = sorted({p for p in prepared if _sha(p) not in self._cache})
        if missing:
            for text, vector in zip(missing, self._embed(missing), strict=True):
                self._cache[_sha(text)] = vector
            if self._cache_path:
                self._cache_path.parent.mkdir(parents=True, exist_ok=True)
                self._cache_path.write_text(json.dumps(self._cache), encoding="utf-8")
        return [self._cache[_sha(p)] for p in prepared]

    def embed_query(self, text: str) -> list[float]:
        return self._embed([f"query: {text}" if self._e5 else text])[0]


class FastEmbedReranker:
    """Cross-encoder do fastembed: le pergunta e trecho juntos e devolve uma nota por trecho."""

    def __init__(self, name: str, *, batch_size: int = 16) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.name = name
        self._model: Any = TextCrossEncoder(model_name=name)
        self._batch_size = batch_size

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        return [float(s) for s in self._model.rerank(query, list(texts), batch_size=self._batch_size)]
