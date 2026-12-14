"""Адаптер fastembed без моделі в теці: зрозуміла помилка без тексту фактів і без звернення до мережі."""

import socket
from pathlib import Path

import pytest

from application.ports.embeddings import EmbeddingError
from infrastructure.embeddings.fastembed import MODEL_NAME, FastembedEmbedder


def test_missing_model_directory_is_an_embedding_error_and_never_goes_online(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        pytest.fail("мережа заборонена")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    embedder = FastembedEmbedder(tmp_path / "no-models")

    with pytest.raises(EmbeddingError) as raised:
        embedder.embed(["секретний текст факту"])

    assert MODEL_NAME in str(raised.value)
    assert "секретний текст факту" not in str(raised.value)
