"""Локальна модель ембедингів на fastembed (ONNX, без PyTorch). Тексти не покидають процес.

Модель лежить у теці образу й береться лише звідти (`local_files_only`): під час роботи мережа не
потрібна. Завантажує її один раз, під час збірки образу, `python -m infrastructure.embeddings.fastembed <тека>`.
"""

import sys
from collections.abc import Sequence
from pathlib import Path

from fastembed import TextEmbedding

from application.ports.embeddings import EmbeddingError

# Багатомовна (є українська), 384 виміри, ~220 МБ.
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class FastembedEmbedder:
    def __init__(self, model_dir: Path, model: str = MODEL_NAME) -> None:
        self._model_dir = model_dir
        self._name = model
        self._loaded: TextEmbedding | None = None

    @property
    def model(self) -> str:
        return self._name

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            return [
                [float(number) for number in vector]
                for vector in self._model().embed(list(texts))
            ]
        except EmbeddingError:
            raise
        except Exception as error:
            raise EmbeddingError(
                f"модель {self._name} не порахувала вектори ({type(error).__name__})"
            ) from None

    def _model(self) -> TextEmbedding:
        if self._loaded is None:
            try:
                self._loaded = TextEmbedding(
                    self._name,
                    cache_dir=str(self._model_dir),
                    local_files_only=True,
                )
            except Exception as error:
                raise EmbeddingError(
                    f"модель {self._name} не завантажилась з {self._model_dir} "
                    f"({type(error).__name__})"
                ) from None
        return self._loaded


def download(model_dir: Path, model: str = MODEL_NAME) -> None:
    """Єдине місце, де потрібна мережа: збірка образу кладе модель у `model_dir`."""
    TextEmbedding(model, cache_dir=str(model_dir))


if __name__ == "__main__":
    download(Path(sys.argv[1]))
