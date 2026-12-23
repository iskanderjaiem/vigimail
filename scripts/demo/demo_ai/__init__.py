"""An AI made of plain rules, for the demo mailbox only. It needs no key and no network."""

from __future__ import annotations

import asyncio
from datetime import date
import re
from typing import Any

import voluptuous as vol

from homeassistant.components import ai_task
from homeassistant.components.ai_task import (
    AITaskEntity,
    AITaskEntityFeature,
    GenDataTask,
    GenDataTaskResult,
)
from homeassistant.components.conversation import ChatLog
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

CONFIG_SCHEMA = vol.Schema({}, extra=vol.ALLOW_EXTRA)

# What a request looks like, the kind of watch, its name in English and in French, the words
_WISHES = [
    (r"grocer|courses", "dates", "Groceries", "Courses", "green grocer, panier vert"),
    (r"guest|voyageur", "dates", "Guests", "Voyageurs", "booking, réservation"),
    (r"trial|essai", "dates", "Free trials", "Essais gratuits", "free month, mois offert"),
    (r"power cut|coupure", "event", "Power cut", "Coupure", "works near, travaux près"),
    (r"late|retard", "event", "Late parcel", "Colis en retard", "parcel, colis"),
    (r"parcel|colis|deliver|livraison", "dates", "Parcels", "Colis", "parcel, colis"),
    (r"payslip|paie", "absence", "Payslip", "Fiche de paie", "payslip, fiche de paie"),
    (r"food|repas|meal", "total", "Meals", "Repas livrés", "noodle, nouille"),
    (r"", "change", "Electricity", "Électricité", "electricity bill, facture d'électricité"),
]
# What a slot is about and what the email says, in English and in French
_SLOTS = [
    (
        r"Grocer|Panier",
        ("Grocery delivery", "Livraison des courses"),
        ("Your order is confirmed.", "Votre commande est confirmée."),
    ),
    (
        r"Sam",
        ("Sam and 1 guest", "Sam et 1 voyageur"),
        ("Sam booked your place.", "Sam a réservé chez vous."),
    ),
    (
        r"Pigeon",
        ("Parcel", "Colis"),
        ("Your parcel comes this evening.", "Votre colis arrive ce soir."),
    ),
    (
        r"Popcorn",
        ("Popcorn TV free month ends", "Popcorn TV, fin du mois offert"),
        ("A free month of Popcorn TV.", "Un mois de Popcorn TV offert."),
    ),
    (r"", ("Power cut", "Coupure"), ("A power cut is planned.", "Une coupure est prévue.")),
]
# What the home has to do, up to the end of the sentence
_THEN = re.compile(r"\b(?:run|start|turn (?:on|off)|lance|allume|éteins|active)\b[^,.]*")
_DAY = re.compile(r"(\d{1,2}) ([a-zéû]+) (\d{4})(?:\D{1,12}(\d{1,2}:\d\d))?", re.IGNORECASE)
_MONTHS = [
    "january|janvier",
    "february|février",
    "march|mars",
    "april|avril",
    "may|mai",
    "june|juin",
    "july|juillet",
    "august|août",
    "september|septembre",
    "october|octobre",
    "november|novembre",
    "december|décembre",
]


def _request(instructions: str) -> str:
    return re.search(r'"""\n(.*?)\n"""', instructions, re.S)[1].lower()


def _wish(request: str) -> tuple[str, ...]:
    return next(wish for wish in _WISHES if re.search(wish[0], request))


def _setup(instructions: str) -> dict[str, Any]:
    request = _request(instructions)
    _, kind, english, french, words = _wish(request)
    percent = re.search(r"(\d+)\s?%", request)
    limit = re.search(r"(\d+)\s?€|€\s?(\d+)", request)
    anyone = english in ("Power cut", "Late parcel", "Free trials")
    return {
        "name": french if "French" in instructions else english,
        "kind": kind,
        "search_words": words,
        "anyone": anyone,
        "phrases": words if anyone else "",
        "remind": bool(re.search(r"remind|warn|rappel|préviens", request)),
        "min_change": int(percent[1]) if percent else 0,
        "limit": int(limit[1] or limit[2]) if limit else 0,
        "only_increase": bool(re.search(r"goes up|increase|augmente", request)),
        "then": then[0] if (then := _THEN.search(request)) else "",
    }


def _action(instructions: str) -> dict[str, Any]:
    """Find a scenario by the words of its name."""
    request = _request(instructions)
    rows = re.findall(r"^(\d+) \| \S+ \| (.*)$", instructions, re.M)
    number = next((n for n, name in rows if name.lower() in request), "0")
    minutes = re.search(r"(\d+) min", request)
    over = re.search(r"over|fini|terminé", request)
    return {
        "number": number,
        "turn": "off" if re.search(r"turn off|éteins", request) else "on",
        "when": "before" if minutes else "end" if over else "now",
        "minutes": int(minutes[1]) if minutes else 0,
    }


def _search(instructions: str) -> dict[str, Any]:
    words = _wish(_request(instructions))[-1].split(", ")
    rows = re.findall(r"^(\d+) \| (.*? \| .*?) \|", instructions, re.M)
    kept = [number for number, mail in rows if any(word in mail.lower() for word in words)]
    return {"groups": ", ".join(kept) or "0"}


def _when(email: str) -> dict[str, str]:
    """Read `24 December 2026, between 18:00 and 20:00`, or two dates with their hours."""

    def write(day: re.Match[str], hour: str | None) -> str:
        month = next(i for i, name in enumerate(_MONTHS, 1) if day[2].lower() in name.split("|"))
        return f"{date(int(day[3]), month, int(day[1])).isoformat()} {hour or ''}".strip()

    first, *others = _DAY.finditer(email)
    end = ""
    if others:
        end = write(others[-1], others[-1][4])
    elif until := re.match(r" (?:and|et) (\d\d:\d\d)", email[first.end() :]):
        end = write(first, until[1])
    return {"start": write(first, first[4]), "end": end, "written": first[0]}


def _reading(instructions: str) -> dict[str, Any]:
    email = re.search(r"<email>\n(.*?)\n</email>", instructions, re.S)[1]
    french = "French" in instructions
    names, says = next(slot[1:] for slot in _SLOTS if re.search(slot[0], email))
    summary = says[french]
    if "- match:" in instructions and re.search("electricity will be off|coupée", email):
        quote = re.search(r"[^.\n,]*(?:electricity will be off|sera coupée)[^\n]*", email)[0]
        return {"match": True, "quote": quote, "summary": summary, **_when(email)}
    if "- match:" in instructions:
        late = re.search(r"[^.\n]*\b(?:late|retard)\b[^.\n]*\.", email)
        said = ("two days late", "deux jours de retard") if late else ("tomorrow", "demain")
        summary = f"Votre colis : {said[1]}." if french else f"Your parcel: {said[0]}."
        return {"match": bool(late), "quote": late[0] if late else "", "summary": summary}
    if "- written:" in instructions:
        slots = [{"label": names[french], **_when(email)}] if _DAY.search(email) else []
        return {"relevant": True, "items": slots, "summary": summary}
    amount = re.search(r"(?:due|paid|payer|payé) ?: (€[\d.]+|[\d,]+ €)", email)
    if re.search("bill|facture", email):
        summary = "Votre facture est prête." if french else "Your bill is ready."
    else:
        summary = "Votre repas est en route." if french else "Your meal is on its way."
    items = [{"label": "Montant" if french else "Amount", "value": amount[1]}] if amount else []
    return {"relevant": True, "items": items, "summary": summary}


# Who writes, what it is about, what it expects, what happens then, and the sentence
_INBOX = [
    (
        r"(?s)Pigeon.*(?:today|aujourd)",
        ("delivery", "know"),
        ("Parcel delivery", "Livraison du colis"),
        ("Your parcel comes this evening.", "Votre colis arrive ce soir."),
    ),
    (
        r"Smile Clinic|Sourire",
        ("appointment", "know"),
        ("Dentist", "Dentiste"),
        ("Dr Rivera sees you at the clinic.", "Le Dr Rivera vous attend à la clinique."),
    ),
    (
        r"Clear Water|Eau Claire",
        ("money", "pay"),
        ("Water bill", "Facture d'eau"),
        ("The water bill is still to be paid.", "La facture d'eau reste à payer."),
    ),
    (
        r"Maya",
        ("message", "answer"),
        ("", ""),
        (
            "Maya wants to know if the technician can come on Monday morning.",
            "Maya demande si le technicien peut passer lundi matin.",
        ),
    ),
    (
        r"Keys|Les clés",
        ("message", "know"),
        ("", ""),
        (
            "Sam left the keys with the neighbours, at number 14.",
            "Sam a laissé les clés chez les voisins, au numéro 14.",
        ),
    ),
    (
        r"Green Grocer|Panier Vert",
        ("delivery", "know"),
        ("Grocery delivery", "Livraison des courses"),
        ("Green Grocer brings your groceries.", "Panier Vert livre vos courses."),
    ),
    (
        r"Networks|Réseau",
        ("other", "know"),
        ("Power cut", "Coupure de courant"),
        ("The power will be off for works.", "Le courant sera coupé pour des travaux."),
    ),
    (
        r"Nests|Nids",
        ("trip", "know"),
        ("Sam's stay", "Séjour de Sam"),
        ("Sam booked your place.", "Sam a réservé chez vous."),
    ),
]


def _inbox(instructions: str) -> dict[str, Any]:
    french = "French" in instructions
    entries = []
    for number, email in re.findall(r'<email number="(\d+)">\n(.*?)\n</email>', instructions, re.S):
        found = next((kind for kind in _INBOX if re.search(kind[0], email)), None)
        if found is None:
            subject = re.search(r"Subject: (.*)", email)[1]
            entries.append({"number": number, "need": "none", "topic": "other", "summary": subject})
            continue
        _, (topic, need), names, says = found
        amount = re.search(r"(?:due|payer) ?: (€[\d.]+|[\d,]+ €)", email)
        when = _when(email) if _DAY.search(email) else {}
        entries.append(
            {
                "number": number,
                "need": need,
                "topic": topic,
                "summary": says[french],
                "amount": amount[1] if amount else "",
                "what": names[french],
                **when,
            }
        )
    return {"emails": entries}


# A question, and what the lines that answer it hold
_QUESTIONS = [
    (r"parcel|colis", r"parcel|colis"),
    (r"pay|payer", r"not paid yet"),
    (r"dentist|appointment|rendez-vous", r"dentist"),
    (r"grocer|courses", r"grocer|courses"),
]


def _with_hours(text: str, hours: str, french: bool) -> str:
    """Write `your parcel comes this evening, between 20:00 and 22:00`."""
    text, (start, _, end) = text.rstrip("."), hours.partition("–")
    if end:
        return f"{text} entre {start} et {end}" if french else f"{text} between {start} and {end}"
    return f"{text} à {start}" if french else f"{text} at {start}"


def _question(instructions: str) -> dict[str, Any]:
    question = _request(instructions)
    lines = re.findall(r"^(\d+)\. (.*)$", instructions, re.M)
    wanted = next((words for asked, words in _QUESTIONS if re.search(asked, question)), None)
    for number, line in lines:
        if not (wanted and re.search(wanted, line, re.IGNORECASE)):
            continue
        parts = line.split(" | ")
        if hours := re.search(r"planned \S+ (\d\d:\d\d)(?: to \S+T(\d\d:\d\d))?", line):
            slot = "–".join(filter(None, hours.groups()))
            text = _with_hours(parts[-1], slot, "French" in instructions) + "."
        else:
            text = next((part for part in parts[2:] if part.endswith(".")), "")
        return {"asked": question, "certain": True, "answer": text, "lines": number}
    return {"asked": question, "certain": False, "answer": "", "searches": question[:30]}


def _answer(instructions: str) -> dict[str, Any]:
    return {"found": False, "answer": ""}


def _morning(instructions: str) -> dict[str, Any]:
    french = "French" in instructions
    facts = {
        title: [line[2:].split(" | ") for line in block.strip().splitlines()]
        for title, block in re.findall(
            r"^([A-Z][a-z ]+):\n((?:- .*\n?)+)", instructions, re.MULTILINE
        )
    }

    def planned(day: str) -> str:
        told = [_with_hours(details, hours, french) for hours, _, details in facts.get(day, [])]
        return (", et " if french else ", and ").join(told)

    said = []
    if today := planned("Today"):
        said.append(today)
    if tomorrow := planned("Tomorrow"):
        lower = re.sub(r"^(Le|Votre|Your)\b", lambda first: first[0].lower(), tomorrow)
        said.append(f"{'Demain' if french else 'Tomorrow'}, {lower}")
    said += [summary.rstrip(".") for _, summary, *_ in facts.get("Waits for them", [])]
    return {"text": " ".join(f"{sentence}." for sentence in said)}


class DemoAI(AITaskEntity):
    """Answers a little slower than the rules need, like a real model."""

    _attr_name = "Demo AI"
    _attr_unique_id = "demo_ai"
    _attr_supported_features = AITaskEntityFeature.GENERATE_DATA

    async def _async_generate_data(self, task: GenDataTask, chat_log: ChatLog) -> GenDataTaskResult:
        await asyncio.sleep(0.6)
        steps = {
            "Vigimail setup": _setup,
            "Vigimail search": _search,
            "Vigimail action": _action,
            "Vigimail reading": _reading,
            "Vigimail inbox": _inbox,
            "Vigimail question": _question,
            "Vigimail answer": _answer,
            "Vigimail morning": _morning,
        }
        answer = steps[task.name](task.instructions)
        return GenDataTaskResult(conversation_id=chat_log.conversation_id, data=answer)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Add the AI."""
    await hass.data[ai_task.DATA_COMPONENT].async_add_entities([DemoAI()])
    return True
