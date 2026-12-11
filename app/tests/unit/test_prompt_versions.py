"""Версія промптів запису: сервер рахує її з вмісту файлів промптів, агент її не задає."""

import pytest

from application.ports.prompts import PromptKey
from application.prompt_versions import PromptVersions, prompt_versions
from infrastructure.prompts.catalog import FilePrompts

Texts = dict[PromptKey, str]


def versions_of(texts: Texts) -> PromptVersions:
    return prompt_versions(FilePrompts(texts))


@pytest.fixture
def root() -> Texts:
    return {key: f"text of {key.value}" for key in PromptKey}


def changed(texts: Texts, key: PromptKey, text: str) -> Texts:
    return texts | {key: text}


def test_the_version_is_a_non_empty_value_taken_from_the_files(root: Texts) -> None:
    versions = versions_of(root)
    assert versions.analysis != ""
    assert versions.cv != ""
    assert versions.cover_letter != ""


def test_the_same_files_give_the_same_version(root: Texts) -> None:
    assert versions_of(root) == versions_of(dict(root))


def test_a_changed_analysis_rubric_changes_the_analysis_version(root: Texts) -> None:
    after = versions_of(changed(root, PromptKey.ANALYSIS_RUBRIC, "a stricter rubric"))
    assert after.analysis != versions_of(root).analysis


def test_a_changed_cv_rules_file_changes_the_cv_version(root: Texts) -> None:
    after = versions_of(changed(root, PromptKey.DOCUMENTS_CV_RULES, "new CV rules"))
    assert after.cv != versions_of(root).cv


def test_a_changed_cover_letter_rules_file_changes_the_letter_version(
    root: Texts,
) -> None:
    after = versions_of(
        changed(root, PromptKey.DOCUMENTS_COVER_LETTER_RULES, "new letter rules")
    )
    assert after.cover_letter != versions_of(root).cover_letter


def test_a_changed_tool_prompt_of_the_step_changes_the_version(root: Texts) -> None:
    after = versions_of(changed(root, PromptKey.MCP_TOOL_SAVE_ANALYSIS, "new text"))
    assert after.analysis != versions_of(root).analysis


def test_a_change_to_one_kind_leaves_the_other_versions_alone(root: Texts) -> None:
    before = versions_of(root)
    after = versions_of(changed(root, PromptKey.DOCUMENTS_CV_RULES, "new CV rules"))
    assert (after.analysis, after.cover_letter) == (
        before.analysis,
        before.cover_letter,
    )


def test_a_file_of_an_unrelated_step_changes_no_version(root: Texts) -> None:
    after = versions_of(changed(root, PromptKey.TRIAGE_RULES, "new triage rules"))
    assert after == versions_of(root)


def test_the_three_kinds_have_different_versions(root: Texts) -> None:
    versions = versions_of(root)
    assert len({versions.analysis, versions.cv, versions.cover_letter}) == 3
