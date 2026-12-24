"""An AI made of plain rules, which answers the way a good model does."""

from __future__ import annotations

from collections.abc import Callable
import re
from typing import Any

from homeassistant.components.ai_task import (
    AITaskEntity,
    AITaskEntityFeature,
    GenDataTask,
    GenDataTaskResult,
)
from homeassistant.components.conversation import ChatLog

type Answer = dict[str, Any] | str | Exception
AMOUNT = r"\d+(?:[.,]\d{2})?\s?€|\$\d+(?:\.\d{2})?"


def request_of(instructions: str) -> str:
    """Return what the person asked for."""
    return re.search(r'"""\n(.*?)\n"""', instructions, re.S)[1]


def email_of(instructions: str) -> str:
    """Return the email to read."""
    return re.search(r"<email>\n(.*?)\n</email>", instructions, re.S)[1]


def emails_of(instructions: str) -> dict[int, str]:
    """Return the emails to sort, or to answer from."""
    found = re.findall(r'<email number="(\d+)">\n(.*?)\n</email>', instructions, re.S)
    return {int(number): email for number, email in found}


class Brain:
    """Answers, and remembers what it was asked."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.understanding: dict[str, Any] = {
            "name": "Electricity",
            "kind": "change",
            "search_words": "kilowatt, electricity, bill",
        }
        self.groups = "1"
        self.read: Callable[[str, str], Answer] = self.read_total
        self.gists: dict[str, dict[str, Any]] = {}
        """What to say about the emails that hold some words."""
        self.action: Answer = {"actions": []}
        self.plan: dict[str, Any] = {"answer": ""}
        self.found: dict[str, Any] = {"found": False, "answer": ""}
        self.day: Answer = {"text": "Your day, in a few words."}
        self.next: list[Answer] = []
        """Answers given first, before the rules."""

    @property
    def readings(self) -> int:
        """Return how many emails were read."""
        return self.count("reading")

    def count(self, step: str) -> int:
        """Return how many times something was asked."""
        return sum(name == step for name, _ in self.calls)

    def last(self, step: str) -> str:
        """Return the last instructions of a kind."""
        return next(told for name, told in reversed(self.calls) if name == step)

    def __call__(self, task: str, instructions: str) -> Answer:
        name = task.removeprefix("Vigimail ")
        self.calls.append((name, instructions))
        if self.next:
            return self.next.pop(0)
        if name == "setup":
            return self.understanding
        if name == "search":
            return {"groups": self.groups}
        if name == "action":
            return self.action
        if name == "inbox":
            return self.sort(instructions)
        if name == "question":
            return self.plan
        if name == "answer":
            return self.found
        if name == "morning":
            return self.day
        return self.read(request_of(instructions), email_of(instructions))

    def sort(self, instructions: str) -> Answer:
        """Say what each email expects."""
        entries = []
        for number, email in emails_of(instructions).items():
            known = next((gist for words, gist in self.gists.items() if words in email), {})
            subject = re.search(r"Subject: (.*)", email)[1]
            entry = {"need": "none", "topic": "other", "summary": subject}
            entries.append({"number": str(number)} | entry | known)
        return {"emails": entries}

    @staticmethod
    def read_total(_request: str, email: str) -> Answer:
        """Read the amount of a bill, and the contract it is about."""
        amount = re.search(rf"(?:total|montant|amount)[^\d$]*({AMOUNT})", email, re.I)
        contract = re.search(r"(?:contract|line|ligne) (\d+)", email)
        items = (
            [{"label": contract[1] if contract else "Total", "value": amount[1]}] if amount else []
        )
        return {"relevant": True, "items": items, "summary": "A bill."}


class FakeAI(AITaskEntity):
    """An AI Task entity on top of a brain."""

    _attr_supported_features = AITaskEntityFeature.GENERATE_DATA

    def __init__(self, brain: Callable[[str, str], Answer], name: str = "Test AI") -> None:
        self._brain = brain
        self._attr_name = name
        self._attr_unique_id = name

    async def _async_generate_data(self, task: GenDataTask, chat_log: ChatLog) -> GenDataTaskResult:
        answer = self._brain(task.name, task.instructions)
        if isinstance(answer, Exception):
            raise answer
        return GenDataTaskResult(conversation_id=chat_log.conversation_id, data=answer)
