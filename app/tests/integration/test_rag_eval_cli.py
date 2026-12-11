"""CLI `python -m bootstrap.rag_eval`: знеособлений приклад з репо проходить без мережі й LLM."""

import socket
from pathlib import Path

import pytest

from bootstrap.rag_eval import main

SAMPLE = Path(__file__).parent.parent / "fixtures" / "rag_eval_sample.json"


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        pytest.fail("мережа заборонена")

    monkeypatch.setattr(socket.socket, "connect", refuse)


def test_sample_passes_with_expected_numbers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main([str(SAMPLE)]) == 0
    out = capsys.readouterr().out
    assert "Вимога 1: recall@5=1.000 recall@10=1.000 precision@5=0.200" in out
    assert "Вимога 3: recall@5=0.500 recall@10=0.500 precision@5=0.200" in out
    assert "Вимога 4: recall@5=0.000 recall@10=0.000 precision@5=0.000" in out
    assert "Вимога 5: без правильного факту" in out
    assert "Разом: вимог 5, з правильним фактом 4, без правильного факту 1" in out
    assert "Середнє: recall@5=0.625 recall@10=0.625 precision@5=0.150" in out
    assert "Python" not in out


def test_broken_file_gives_error_and_nonzero_exit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert main([str(broken)]) != 0
    captured = capsys.readouterr()
    assert "JSON" in captured.err
    assert captured.out == ""


def test_missing_file_gives_error_and_nonzero_exit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(tmp_path / "nope.json")]) != 0
    assert "не вдалося прочитати" in capsys.readouterr().err
