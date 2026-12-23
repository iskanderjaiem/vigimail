"""Learn where a sender writes the value, so the next emails need no AI.

Two emails read by the AI are enough: what surrounds the value in both of them becomes a
rule. The rule only holds short, masked pieces of the template ("montant est de "), never
the email. A rule that finds nothing, or hesitates, hands the email back to the AI.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import hashlib
import re
from typing import Any

from .amounts import (
    NUMBER,
    decimal_separator,
    fold,
    is_month_name,
    parse_amount,
    parse_number,
    unit_near,
)

_LEFT = 60
_RIGHT = 24
_MAX_CONTEXTS = 6
# Every tenth email is still read by the AI, to notice a rule that went stale
SPOT_CHECK_EVERY = 10

_LONG_NUMBER = re.compile(r"(?<!\d)\d(?:[ .\-]?\d){3,}(?!\d)")
_VALUE = re.compile(rf"(?<![\d.,])(?:(\d{{1,6}}\s?[€$£]\s?\d{{2}})(?!\d)|({NUMBER}))")


@dataclass(slots=True, frozen=True)
class Learned:
    """What a rule found in an email."""

    label: str
    written: str
    value: float
    unit: str | None


def template_key(sender: str, subject: str) -> str:
    """Identify emails written from the same template."""
    words = [
        "@" if is_month_name(word) else re.sub(r"\d+", "#", word) for word in fold(subject).split()
    ]
    raw = f"{sender.casefold()}|{' '.join(words)}"
    return hashlib.sha1(raw.encode(), usedforsecurity=False).hexdigest()[:16]


def _flatten(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _mask(flat: str) -> str:
    """Hide digits and case, one character for one character."""
    return "".join(
        "#" if char.isdigit() else low if len(low := char.lower()) == 1 else char for char in flat
    )


def _context(mask: str, start: int, end: int) -> list[str]:
    return [mask[max(0, start - _LEFT) : start], mask[end : end + _RIGHT]]


def _values(flat: str, decimal: str | None) -> Iterator[tuple[int, int, str, float]]:
    for match in _VALUE.finditer(flat):
        if match[1]:
            amount = parse_amount(match[1])
            number = amount.value if amount else None
        else:
            number = parse_number(match[2], decimal)
        if number is not None:
            yield match.start(), match.end(), match[0], number


def _has_unit(flat: str, start: int, end: int, written: str, unit: str) -> bool:
    return any(char in written for char in "€$£") or unit_near(flat, start, end, unit) == unit


def _label_number(label: str) -> str | None:
    """Return the phone or contract number in a label, None unless there is exactly one."""
    found = _LONG_NUMBER.findall(label)
    if len(found) != 1 or re.search(r"\d", label.replace(found[0], "")):
        return None
    return re.sub(r"\D", "", found[0])


def _number_pattern(digits: str) -> re.Pattern[str]:
    """Match numbers as long as this one, with or without separators."""
    return re.compile(rf"(?<!\d)\d(?:[ .\-]?\d){{{len(digits) - 1}}}(?!\d)")


def make_sample(text: str, label: str, value: float, unit: str | None) -> dict[str, Any] | None:
    """Remember the surroundings of a value the AI just read."""
    flat = _flatten(text)
    mask = _mask(flat)
    decimal = decimal_separator(flat)
    places = [
        (start, end, written)
        for start, end, written, number in _values(flat, decimal)
        if abs(number - value) < 0.0005
    ]
    if not places:
        return None
    # The same number may also be a date or an order number: trust the ones with a unit
    named = [place for place in places if unit and _has_unit(flat, *place, unit)]
    sample: dict[str, Any] = {
        "values": [
            _context(mask, start, end) for start, end, _ in (named or places)[:_MAX_CONTEXTS]
        ],
        "unit": unit,
        "label": label,
        "named": bool(named),
    }
    if wanted := _label_number(label):
        labels = [
            _context(mask, match.start(), match.end())
            for match in _number_pattern(wanted).finditer(flat)
            if re.sub(r"\D", "", match[0]) == wanted
        ][:_MAX_CONTEXTS]
        if not labels:
            return None
        sample["labels"] = labels
    return sample


def _common(first: list[str], second: list[str]) -> tuple[str, str]:
    """Return what two contexts share, next to the value."""
    left = 0
    while left < min(len(first[0]), len(second[0])) and first[0][-left - 1] == second[0][-left - 1]:
        left += 1
    right = 0
    while right < min(len(first[1]), len(second[1])) and first[1][right] == second[1][right]:
        right += 1
    return first[0][len(first[0]) - left :], first[1][:right]


def _anchors(first: list[list[str]], second: list[list[str]]) -> list[tuple[str, str]]:
    """Return the shared contexts, the most telling first."""
    shared = {_common(one, two) for one in first for two in second}
    telling = [pair for pair in shared if sum(char.isalpha() for char in pair[0]) >= 4]
    return sorted(telling, key=lambda pair: len(pair[0]) + len(pair[1]), reverse=True)


def _trimmed(anchor: tuple[str, str]) -> Iterator[tuple[str, str]]:
    """Yield shorter versions first: they survive small changes in the template."""
    left, right = anchor
    for size in (15, 25, 40, _LEFT):
        yield left[-size:], right[:6]
        if len(left) <= size:
            break


def _find(anchor: tuple[str, str], mask: str, start: int, end: int) -> bool:
    return mask[:start].endswith(anchor[0]) and mask[end:].startswith(anchor[1])


def _find_value(
    anchor: tuple[str, str], flat: str, mask: str, decimal: str | None, unit: str | None
) -> tuple[str, float] | None:
    """Return the value next to an anchor, None when there is none or several."""
    found = {
        number: written
        for start, end, written, number in _values(flat, decimal)
        if _find(anchor, mask, start, end)
        and (unit is None or _has_unit(flat, start, end, written, unit))
    }
    if len(found) != 1:
        return None
    number, written = next(iter(found.items()))
    return written, number


def _find_label(
    anchor: tuple[str, str], pattern: re.Pattern[str], flat: str, mask: str
) -> str | None:
    found = {
        re.sub(r"\D", "", match[0])
        for match in pattern.finditer(flat)
        if _find(anchor, mask, match.start(), match.end())
    }
    return found.pop() if len(found) == 1 else None


def learn(
    first: dict[str, Any], second: dict[str, Any], text: str, value: float
) -> dict[str, Any] | None:
    """Build a rule from two samples. `text` and `value` belong to the second one."""
    if first["unit"] != second["unit"] or ("labels" in first) != ("labels" in second):
        return None
    if "labels" not in first and fold(first["label"]) != fold(second["label"]):
        return None
    flat = _flatten(text)
    mask = _mask(flat)
    decimal = decimal_separator(flat)
    rule: dict[str, Any] = {
        "unit": second["unit"],
        "label": second["label"],
        "named": first["named"] and second["named"],
        "reads": 0,
    }
    unit = rule["unit"] if rule["named"] else None
    for anchor in _anchors(first["values"], second["values"]):
        for candidate in _trimmed(anchor):
            found = _find_value(candidate, flat, mask, decimal, unit)
            if found and abs(found[1] - value) < 0.0005:
                rule["value"] = list(candidate)
                break
        if "value" in rule:
            break
    if "value" not in rule:
        return None
    if "labels" in first:
        wanted = _label_number(second["label"])
        assert wanted is not None
        pattern = _number_pattern(wanted)
        for anchor in _anchors(first["labels"], second["labels"]):
            for candidate in _trimmed(anchor):
                if _find_label(candidate, pattern, flat, mask) == wanted:
                    rule["label_at"] = list(candidate)
                    return rule
        return None
    return rule


def apply(rule: dict[str, Any], text: str) -> Learned | None:
    """Read an email with a rule. None sends it to the AI."""
    flat = _flatten(text)
    mask = _mask(flat)
    left, right = rule["value"]
    unit = rule["unit"] if rule["named"] else None
    found = _find_value((left, right), flat, mask, decimal_separator(flat), unit)
    if found is None:
        return None
    label = rule["label"]
    if "label_at" in rule:
        known = _label_number(label)
        if known is None:
            return None
        left, right = rule["label_at"]
        digits = _find_label((left, right), _number_pattern(known), flat, mask)
        if digits is None:
            return None
        # Written like the labels already known: with or without separators
        label = _like(label, digits)
    return Learned(label, found[0], found[1], rule["unit"])


def _like(model: str, digits: str) -> str:
    """Write digits with the separators of another label."""
    remaining = iter(digits)
    return "".join(next(remaining, "") if char.isdigit() else char for char in model)
