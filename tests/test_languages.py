"""Every language says the same thing."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

import pytest

from custom_components.vigimail.messages import Languages, load_all
from custom_components.vigimail.voice import _pattern, _plain
from homeassistant.core import HomeAssistant

ROOT = Path(__file__).parent.parent / "custom_components" / "vigimail"
LANGUAGES = sorted(path.stem for path in (ROOT / "translations").glob("*.json"))
README = sorted(path.name for path in ROOT.parents[1].glob("README*.md"))


def _texts(folder: str, language: str) -> dict[str, str]:
    def flat(value: Any, path: str = "") -> dict[str, str]:
        if isinstance(value, dict):
            pairs = value.items()
        elif isinstance(value, list):
            pairs = enumerate(value)
        else:
            return {path: value}
        return {
            key: text for name, part in pairs for key, text in flat(part, f"{path}.{name}").items()
        }

    return flat(json.loads((ROOT / folder / f"{language}.json").read_text("utf-8")))


def _name(key: str) -> str:
    """There are not as many ways to ask in every language."""
    return re.sub(r"^(\.voice_\w+)\.\d+$", r"\1", key)


def _placeholders(text: str) -> list[str]:
    return sorted(re.findall(r"\{\w+\}", text))


@pytest.mark.parametrize("folder", ["translations", "messages"])
@pytest.mark.parametrize("language", LANGUAGES)
def test_complete(folder: str, language: str) -> None:
    english, texts = _texts(folder, "en"), _texts(folder, language)
    assert {_name(key) for key in texts} == {_name(key) for key in english}
    for key, text in texts.items():
        assert text.strip(), key
        if not key.startswith(".voice_"):
            assert _placeholders(text) == _placeholders(english[key]), key


@pytest.mark.parametrize("name", README)
def test_readme(name: str) -> None:
    """The Marketplace shows README.de.md to a German reader: it must say as much as README.md."""

    def outline(name: str) -> tuple[list[str], list[str], int]:
        text = (ROOT.parents[1] / name).read_text("utf-8")
        for link in re.findall(r"(?:\]\(|href=\"|src=\")((?!http)[^)\"#]+)", text):
            assert (ROOT.parents[1] / link).exists(), link
        titles = re.findall(r"^#+(?= )", text, re.MULTILINE)
        pages = re.findall(r"\]\((https?://[^)]+)\)", text)
        return titles, pages, len(re.findall(r"^(?:\||-|\d\.) ", text, re.MULTILINE))

    assert outline(name) == outline("README.md")


def test_every_sentence_is_used() -> None:
    code = "\n".join(path.read_text("utf-8") for path in ROOT.glob("*.py")).replace("'", '"')
    page = (ROOT / "frontend" / "page.js").read_text("utf-8").replace("`", '"').replace("${", "{")
    for key in json.loads((ROOT / "messages" / "en.json").read_text("utf-8")):
        name = key.removeprefix("page_")
        where = page if name != key else code
        family = name.split("_", 1)[0]
        used = rf'"{re.escape(name)}"|\.{re.escape(name)}\b|"{family}_\{{'
        assert re.search(used, where), key


def test_every_sentence_of_the_page_exists() -> None:
    texts = json.loads((ROOT / "messages" / "en.json").read_text("utf-8"))
    page = (ROOT / "frontend" / "page.js").read_text("utf-8")
    for name in re.findall(r"this\.t\(\s*\"([a-z_]+)\"", page):
        assert f"page_{name}" in texts, name


@pytest.mark.parametrize("language", LANGUAGES)
def test_what_the_page_promises_to_understand(language: str) -> None:
    """The questions shown on the page can be asked aloud, whatever the assistant."""
    messages = load_all()[language]

    def understood(question: str, *keys: str) -> bool:
        sentences = [sentence for key in keys for sentence in messages.all(key)]
        said = _plain(question)
        return any(re.fullmatch(_pattern(one), said, re.IGNORECASE) for one in sentences)

    for question in messages.page["ask_examples"]:
        assert understood(question, "voice_ask", "voice_ask_more"), question
    parcel, news = re.findall(r"[“„«]\s*([^”“»]+?)\s*[”“»]", messages.page["voice_hint"])
    # These two do not depend on the assistant of the home
    assert understood(parcel, "voice_ask")
    assert understood(news, "voice_news")


def test_which_language(hass: HomeAssistant) -> None:
    languages = Languages(hass, load_all())
    assert languages.codes == LANGUAGES
    hass.config.language = "de"
    assert languages.get("fr-CA").language == "fr"
    assert languages.get().language == "de"
    # Not translated: the language of Home Assistant, then English
    assert languages.get("tlh").language == "de"
    hass.config.language = "tlh"
    assert languages.get("tlh").language == "en"


def test_a_value_may_hold_braces() -> None:
    messages = load_all()["en"]
    assert messages.get("changed", old="{new}", new="b") in {"{new} → b", "b → b"}
