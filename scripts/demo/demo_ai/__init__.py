"""An AI made of plain rules, for the demo mailbox only. It needs no key and no network."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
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
from homeassistant.util import dt as dt_util

CONFIG_SCHEMA = vol.Schema({}, extra=vol.ALLOW_EXTRA)

# What a request looks like, the kind of watch, its name in English and in French, the words
_WISHES = [
    (r"grocer|courses", "dates", "Groceries", "Courses", "green grocer, panier vert"),
    (r"guest|voyageur", "dates", "Guests", "Voyageurs", "booking, réservation"),
    (r"trial|essai", "dates", "Free trials", "Essais gratuits", "free month, mois offert"),
    (r"power cut|coupure", "event", "Power cut", "Coupure", "works near, travaux près"),
    (r"late\b|retard", "event", "Late parcel", "Colis en retard", "parcel, colis"),
    (r"delivered|livré\b", "event", "Delivered", "Colis livrés", "parcel has landed, s'est posé"),
    (r"pick-up|relais", "event", "To collect", "Point relais", "pick-up point, point relais"),
    (r"video call|visio", "dates", "Video calls", "Visios", "project call, point projet"),
    (r"school|école", "event", "School", "École", "oak school, des chênes"),
    (r"camera|caméra", "event", "Camera", "Caméra", "camera lost, caméra perdue"),
    (r"internet", "change", "Internet", "Internet", "internet bill, facture internet"),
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
        ("The courier brings your parcel.", "Le livreur apporte votre colis."),
    ),
    (
        r"Popcorn",
        ("Popcorn TV free month ends", "Popcorn TV, fin du mois offert"),
        ("A free month of Popcorn TV.", "Un mois de Popcorn TV offert."),
    ),
    (
        r"Boat|Bateau",
        ("Call with Maya", "Visio avec Maya"),
        ("Maya invites you to a call.", "Maya vous invite à une visio."),
    ),
    (r"", ("Power cut", "Coupure"), ("A power cut is planned.", "Une coupure est prévue.")),
]
# What an email announces, and how to say it in English and in French
_NEWS = [
    (
        r"[^.\n,]*(?:electricity will be off|sera coupée)[^\n]*",
        ("A power cut is planned.", "Une coupure est prévue."),
    ),
    (
        r"[^.\n]*\b(?:late|retard)\b[^.\n]*\.",
        ("Your parcel: two days late.", "Votre colis : deux jours de retard."),
    ),
    (
        r"[^.\n]*(?:been delivered|été livré)[^.\n]*\.",
        ("Your parcel has been delivered to your door.", "Votre colis a été livré à votre porte."),
    ),
    (
        r"[^.\n]*(?:waits for you|vous attend)[^.\n]*\.",
        (
            "Your parcel waits for you at the Corner Bakery.",
            "Votre colis vous attend à la Boulangerie du Coin.",
        ),
    ),
    (
        r"[^.\n]*(?:museum|musée)[^.\n]*\.",
        ("The school trip starts at eight.", "Le départ de la sortie scolaire est à huit heures."),
    ),
    (
        r"[^.\n]*(?:is offline|hors ligne)[^.\n]*\.",
        ("The garden camera is offline.", "La caméra du jardin est hors ligne."),
    ),
]
# What the home has to do, up to the end of the sentence
_THEN = re.compile(
    r"\b(?:run|start|restart|say|send|turn|lance|allume|éteins|active|dis|mets|renvoie|redémarre)\b"
    r"[^,.]*"
)
_COLORS = {
    "red": "red|rouge", "orange": "orange", "yellow": "yellow|jaune", "green": "green|vert",
    "blue": "blue|bleu",
}  # fmt: skip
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
    anyone = english in ("Power cut", "Late parcel", "Free trials", "Delivered", "To collect")
    in_french = "French" in instructions
    words = words.split(", ")[in_french]
    return {
        "name": french if in_french else english,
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
    """Find what acts by the words of its name."""
    request = _request(instructions)
    able, _, sensors = instructions.partition("Its doors and motion sensors")

    def named(text: str) -> list[tuple[str, str]]:
        rows = re.findall(r"^(\d+) \| ([^|]+) \| (.*)$", text, re.M)
        found = []
        for number, kind, name in rows:
            words = [word for word in re.findall(r"[^\W\d_]+", name.lower()) if len(word) > 3]
            known = [word for word in words if word in request]
            if known and (len(known) == len(words) or kind in ("speaker", "door", "motion")):
                found.append((number, kind))
        return found

    minutes = re.search(r"(\d+) min", request)
    during = re.search(r"\b(?:during|pendant)\b", request)
    over = re.search(r"when it is over|fini|terminé", request)
    door = named(sensors) if re.search(r"door|porte", request) else []
    speaks = re.search(r"\b(?:say|dis)\b", request)
    do = "again" if re.search(r"restart|redémarre", request) else "on"
    color = next((name for name, words in _COLORS.items() if re.search(words, request)), "")
    return {
        "actions": [
            {
                "number": number,
                "do": "pause"
                if "robot" in kind
                else "off"
                if re.search(r"turn off|éteins", request)
                else do,
                "color": color if kind == "light" else "",
                "degrees": "",
            }
            for number, kind in named(able)
            if (kind == "speaker") is bool(speaks)
        ],
        "when": "passing"
        if door
        else "before"
        if minutes
        else "start"
        if during
        else "end"
        if over
        else "now",
        "minutes": int(minutes[1]) if minutes else 0,
        "limit": 0,
        "sensor": door[0][0] if door else "0",
        "back": bool(during or re.search(r"until|jusqu", request)),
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
    if "- news, one of:" in instructions:
        for pattern, news in _NEWS:
            if quote := re.search(pattern, email):
                when = _when(email) if "coupée" in quote[0] or "off at" in quote[0] else {}
                return {"news": "yes", "quote": quote[0], "summary": news[french], **when}
        return {"news": "no", "quote": "", "summary": summary}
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
        r"(?s)Pigeon.*(?:arrives tomorrow|arrive demain)",
        ("delivery", "know"),
        ("Parcel delivery", "Livraison du colis"),
        ("The courier brings your parcel.", "Le livreur apporte votre colis."),
    ),
    (
        r"Smile Clinic|Sourire",
        ("appointment", "know"),
        ("Dentist", "Dentiste"),
        ("Dr Rivera sees you at the clinic.", "Le Dr Rivera vous attend à la clinique."),
    ),
    (
        r"Boat Calendar|Agenda Bateau",
        ("appointment", "know"),
        ("Video call", "Visio"),
        ("Maya expects you on a video call.", "Maya vous attend en visio."),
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
    """Write `the courier brings your parcel between 10:00 and 12:00`."""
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
        if hours := re.search(r"planned (\S+) (\d\d:\d\d)(?: to \S+T(\d\d:\d\d))?", line):
            day, *slot = hours.groups()
            french, text = "French" in instructions, parts[-1].rstrip(".")
            if day == (dt_util.now().date() + timedelta(days=1)).isoformat():
                text += " demain" if french else " tomorrow"
            text = _with_hours(text, "–".join(filter(None, slot)), french) + "."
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
        *others, last = told or [""]
        return f"{', '.join(others)}, {'et' if french else 'and'} {last}" if others else last

    said = []
    if today := planned("Today"):
        said.append(today)
    if tomorrow := planned("Tomorrow"):
        lower = re.sub(r"\b(Le|The|Votre|Your)\b", lambda first: first[0].lower(), tomorrow)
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
