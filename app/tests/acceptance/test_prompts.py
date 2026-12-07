"""Кроки для features/prompts_*.feature: агент отримує промпт, опис інструмента чи шаблон із каталогів.

Каталоги `prompts/` і `templates/` справжні (`FilePrompts`, `ScenarioPrompts`, `FileTemplates`);
читаються один раз при імпорті модуля: у тестах файлову систему вже заборонено. Фрагменти в кроках
беруться в «ялинки» «…», бо самі промпти повні лапок. Порівняння «містить» ігнорує різницю між
пробілами й переносами рядків.
"""

import re
from pathlib import Path

import pytest
from pytest_bdd import parsers, scenarios, then, when

from application.ports.prompts import PromptKey
from application.ports.templates import TemplateKey
from application.scenarios.prompts import ScenarioPrompts
from infrastructure.prompts.catalog import FilePrompts
from infrastructure.templates.catalog import FileTemplates

scenarios(
    "features/prompts_analysis.feature",
    "features/prompts_documents.feature",
    "features/prompts_prep.feature",
)

APP = Path(__file__).resolve().parents[2]
PROMPTS_ROOT = APP / "prompts"
PROMPTS = FilePrompts.load(PROMPTS_ROOT)
SCENARIO_PROMPTS = ScenarioPrompts(PROMPTS)
TEMPLATES = FileTemplates.load(APP / "templates")
PROMPT_FILES = {
    path: path.read_bytes().decode("utf-8")
    for path in sorted(PROMPTS_ROOT.rglob("*.md"))
}
TEMPLATE_FILES = {
    key: (
        APP
        / "templates"
        / f"{key.value}{'.txt' if key.value.startswith('mail/') else '.html'}"
    )
    .read_bytes()
    .decode("utf-8")
    for key in TemplateKey
}

CYRILLIC = re.compile("[А-Яа-яІіЇїЄєҐґʼ’]")
# Дані, а не мова промпта: приклад синоніма міста і значення причини в MCP-інструкціях.
DATA_EXAMPLES = ("Мадрид", "фільтр профілю")
OWNER = re.compile(r"\b(Taras|he|his|him|himself)\b")


def squash(text: str) -> str:
    return " ".join(text.split())


class Seen:
    """Що агент побачив: один текст за сценарій."""

    def __init__(self) -> None:
        self.text = ""


@pytest.fixture
def seen() -> Seen:
    return Seen()


@when(parsers.re(r"агент отримує промпт «(?P<key>[^»]+)»$"))
def _get_prompt(seen: Seen, key: str) -> None:
    seen.text = PROMPTS.get(PromptKey(key))


@when(parsers.re(r"агент отримує промпт сценарію «(?P<key>[^»]+)»$"))
def _get_scenario_prompt(seen: Seen, key: str) -> None:
    seen.text = SCENARIO_PROMPTS.get(PromptKey(key))


@when(parsers.re(r"агент отримує шаблон «(?P<key>[^»]+)»$"))
def _get_template(seen: Seen, key: str) -> None:
    seen.text = TEMPLATES.get(TemplateKey(key))


@when(
    parsers.re(
        r"агент отримує промпт «(?P<key>[^»]+)» для «(?P<candidate>[^»]*)» "
        r"із прикладами доменів «(?P<examples>[^»]*)»$"
    )
)
def _get_filled_prompt(seen: Seen, key: str, candidate: str, examples: str) -> None:
    seen.text = PROMPTS.get(PromptKey(key)).format_map(
        {"candidate": candidate, "domain_examples": f" {examples}" if examples else ""}
    )


@then(parsers.re(r"промпт містить «(?P<part>.+)»$"))
def _contains(seen: Seen, part: str) -> None:
    assert squash(part) in squash(seen.text)


@then(parsers.re(r"промпт не містить «(?P<part>.+)»$"))
def _lacks(seen: Seen, part: str) -> None:
    assert squash(part) not in squash(seen.text)


@then(parsers.re(r"промпт дорівнює «(?P<whole>.+)»$"))
def _equals(seen: Seen, whole: str) -> None:
    assert seen.text == whole


@then(parsers.re(r"промпт починається з «(?P<part>.+)»$"))
def _starts(seen: Seen, part: str) -> None:
    assert seen.text.startswith(part)


@then(parsers.re(r"промпт закінчується на «(?P<part>.+)»$"))
def _ends(seen: Seen, part: str) -> None:
    assert seen.text.endswith(part)


@then("промпт займає один рядок")
def _single_line(seen: Seen) -> None:
    assert "\n" not in seen.text


@then(parsers.re(r"промпт має не більше (?P<limit>\d+) символів$"))
def _at_most(seen: Seen, limit: str) -> None:
    assert len(seen.text) <= int(limit), len(seen.text)


@then("промпт не називає власника сервісу")
def _no_owner(seen: Seen) -> None:
    assert not OWNER.search(seen.text)


@then(parsers.re(r"«(?P<first>.+)» стоїть у промпті раніше за «(?P<second>.+)»$"))
def _before(seen: Seen, first: str, second: str) -> None:
    text = squash(seen.text)
    assert text.index(squash(first)) < text.index(squash(second))


@then(parsers.re(r"«(?P<part>.+)» зустрічається в промпті (?P<count>\d+) рази?$"))
def _count(seen: Seen, part: str, count: str) -> None:
    assert squash(seen.text).count(squash(part)) == int(count)


@then(parsers.re(r"промпт збігається з файлом «(?P<key>[^»]+)»$"))
def _is_file(seen: Seen, key: str) -> None:
    assert seen.text == PROMPT_FILES[PROMPTS_ROOT / f"{key}.md"]


@then(parsers.re(r"промпт — це файл «(?P<key>[^»]+)» і хвіст наступного кроку$"))
def _is_file_with_tail(seen: Seen, key: str) -> None:
    body = PROMPT_FILES[PROMPTS_ROOT / f"{key}.md"]
    tail = PROMPT_FILES[PROMPTS_ROOT / "scenarios/next_step.md"]
    assert tail.strip() != ""
    assert seen.text == f"{body}\n\n{tail}"


@then("промпт написаний англійською")
def _english(seen: Seen) -> None:
    assert seen.text.strip() != ""
    assert not CYRILLIC.search(_without_data_examples(seen.text))


@then(parsers.re(r"у промпті лише підстановки «(?P<names>[^»]+)»$"))
def _placeholders(seen: Seen, names: str) -> None:
    found = sorted(set(re.findall(r"\{(\w*)\}", seen.text)))
    assert found == sorted(names.split(";"))
    assert seen.text.count("{") == seen.text.count("}") == len(found) + 1


@then("у промпті не лишилося підстановок")
def _filled(seen: Seen) -> None:
    assert not re.search(r"\{\w*\}", seen.text)


@then("промпт — правила й сім блоків кроків від 0 до 6")
def _setup_structure(seen: Seen) -> None:
    text = seen.text
    assert "\nRules\n- " in text
    paragraphs = text.split("\n\n")
    steps = [p for p in paragraphs if re.match(r"Step \d — ", p)]
    assert [p[:6] for p in steps] == [f"Step {n}" for n in range(7)]
    assert any(p.startswith("Finish. Call get_profile") for p in paragraphs)
    assert len(text) < 5000


def _without_data_examples(text: str) -> str:
    for example in DATA_EXAMPLES:
        text = text.replace(example, "")
    return text


@when("агент читає весь каталог промптів")
def _read_catalog(seen: Seen) -> None:
    seen.text = ""


@then("кожен ключ каталогу має непорожній файл з промптом")
def _every_key_has_a_file() -> None:
    for key in PromptKey:
        assert PROMPTS.get(key).strip() != "", key


@then("жоден файл каталогу не містить кирилиці крім прикладів даних")
def _no_cyrillic_in_files() -> None:
    assert PROMPT_FILES
    for path, text in PROMPT_FILES.items():
        assert not CYRILLIC.search(_without_data_examples(text)), path


@when("агент читає всі шаблони")
def _read_templates(seen: Seen) -> None:
    seen.text = ""


@then("кожен шаблон має непорожній файл")
def _every_template_has_a_file() -> None:
    for key, text in TEMPLATE_FILES.items():
        assert text.strip() != "", key


@then("жоден шаблон не містить скриптів і зовнішніх ресурсів")
def _no_template_is_open() -> None:
    for key in TemplateKey:
        text = TEMPLATES.get(key).lower()
        for forbidden in ("<script", "http://", "https://", "javascript:"):
            assert forbidden not in text, (key, forbidden)
