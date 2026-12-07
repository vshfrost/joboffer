"""scripts/next-tag.sh: наступний тег релізу після мержу в main."""

import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "next-tag.sh"


GIT = "git"


def git(repo: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603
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
    )


def repo_with(
    tmp_path: Path, tags: list[str], *, on_head: tuple[str, ...] = ()
) -> Path:
    """Репо з комітом на кожен тег із `tags` (по порядку), а тоді ще комітом зверху.

    Теги з `on_head` стоять на цьому верхньому коміті."""
    git(tmp_path, "init", "-q")
    for tag in tags:
        git(tmp_path, "commit", "-q", "--allow-empty", "-m", f"before {tag}")
        git(tmp_path, "tag", tag)
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "head")
    for tag in on_head:
        git(tmp_path, "tag", tag)
    return tmp_path


def next_tag(repo: Path) -> str:
    done = subprocess.run(  # noqa: S603
        ["bash", str(SCRIPT)],  # noqa: S607
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def test_without_any_v_tag_no_tag_is_set(tmp_path: Path) -> None:
    assert next_tag(repo_with(tmp_path, [])) == ""


def test_the_patch_of_the_latest_tag_is_bumped(tmp_path: Path) -> None:
    assert next_tag(repo_with(tmp_path, ["v2.0.0"])) == "v2.0.1"


def test_the_highest_version_wins_not_the_latest_created(tmp_path: Path) -> None:
    repo = repo_with(tmp_path, ["v2.1.0", "v2.0.5"])

    assert next_tag(repo) == "v2.1.1"


def test_versions_are_compared_as_numbers_not_as_text(tmp_path: Path) -> None:
    repo = repo_with(tmp_path, ["v2.9.0", "v2.10.0", "v2.9.12"])

    assert next_tag(repo) == "v2.10.1"


def test_when_head_already_has_a_release_tag_no_tag_is_set(tmp_path: Path) -> None:
    repo = repo_with(tmp_path, ["v2.0.0"], on_head=("v2.0.1",))

    assert next_tag(repo) == ""


@pytest.mark.parametrize("tag", ["v2", "foo", "v2.0.0-rc1", "v2.0", "2.0.0"])
def test_tags_not_of_the_form_vXYZ_are_ignored(tmp_path: Path, tag: str) -> None:
    assert next_tag(repo_with(tmp_path, [tag])) == ""


def test_odd_tags_do_not_affect_the_next_tag(tmp_path: Path) -> None:
    repo = repo_with(tmp_path, ["v2.0.0", "v3", "v9.9.9-rc1", "foo"])

    assert next_tag(repo) == "v2.0.1"


def test_an_odd_tag_on_head_does_not_count_as_a_release_tag(tmp_path: Path) -> None:
    repo = repo_with(tmp_path, ["v2.0.0"], on_head=("foo", "v2.0.1-rc1"))

    assert next_tag(repo) == "v2.0.1"
