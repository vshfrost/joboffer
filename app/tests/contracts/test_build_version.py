"""Версія збірки: файл VERSION, інакше `git describe --tags --always`, інакше `unknown`."""

import subprocess
from pathlib import Path

import pytest

from infrastructure.version import BuildVersion

GIT = "git"


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603
        [
            GIT,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "tag.gpgsign=false",
            *args,
        ],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def test_a_version_file_is_the_version(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_text("v2.0.3\n", encoding="utf-8")

    assert BuildVersion(tmp_path / "VERSION").read() == "v2.0.3"


def test_the_version_file_wins_over_git(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "first")
    git(tmp_path, "tag", "v1.0.0")
    (tmp_path / "VERSION").write_text("v2.0.3\n", encoding="utf-8")

    assert BuildVersion(tmp_path / "VERSION").read() == "v2.0.3"


def test_without_a_file_the_version_is_git_describe_of_a_tagged_checkout(
    tmp_path: Path,
) -> None:
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "first")
    git(tmp_path, "tag", "v2.0.0")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "second")

    version = BuildVersion(tmp_path / "VERSION").read()

    assert version == git(tmp_path, "describe", "--tags", "--always")
    assert version.startswith("v2.0.0-1-g")


def test_without_a_file_and_a_tag_the_version_is_the_short_commit(
    tmp_path: Path,
) -> None:
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "first")

    assert BuildVersion(tmp_path / "VERSION").read() == git(
        tmp_path, "rev-parse", "--short", "HEAD"
    )


def test_without_a_file_and_outside_a_git_repo_the_version_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))

    assert BuildVersion(tmp_path / "VERSION").read() == "unknown"


def test_without_a_file_and_without_git_installed_the_version_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "first")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))

    assert BuildVersion(tmp_path / "VERSION").read() == "unknown"
