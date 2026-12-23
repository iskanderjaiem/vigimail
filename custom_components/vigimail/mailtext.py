"""Turn an email into clean text."""

from __future__ import annotations

from dataclasses import dataclass
from email.header import decode_header, make_header
from email.message import EmailMessage
from html.parser import HTMLParser
from io import BytesIO
import logging
import re
from typing import override

from .amounts import fold

_LOGGER = logging.getLogger(__name__)

MAX_TEXT = 12_000
MAX_PDF_BYTES = 6 * 1024 * 1024
MAX_PDF_FILES = 3
MAX_PDF_PAGES = 6

_VOID = {"br", "img", "hr", "input", "meta", "link", "area", "base", "col", "source", "wbr"}
_SKIP = {"script", "style", "head", "title", "template", "noscript"}
_BLOCK = {
    "address", "article", "blockquote", "div", "dl", "dt", "dd", "footer", "h1", "h2", "h3",
    "h4", "h5", "h6", "header", "li", "main", "ol", "p", "pre", "section", "table", "tr", "ul",
}  # fmt: skip
_TABLE_PARTS = {"caption", "colgroup", "tbody", "td", "tfoot", "th", "thead", "tr"}
_CELLS = {"caption", "table", "td", "th"}
# Tags that end without saying so when another one starts, and where to stop looking for them
_IMPLIED = {
    **dict.fromkeys(_BLOCK, ({"p"}, _CELLS)),
    "li": ({"li"}, {"ol", "ul"}),
    **dict.fromkeys(("dd", "dt"), ({"dd", "dt"}, {"dl"})),
    **dict.fromkeys(("td", "th"), ({"td", "th"}, {"table"})),
    "tr": ({"td", "th", "tr"}, {"table"}),
    **dict.fromkeys(("tbody", "tfoot", "thead"), (_TABLE_PARTS, {"table"})),
}
_ZERO = re.compile(r"0*\.?0+\s*[a-z%]*")
_RELATIVE = re.compile(r"[\d.]+\s*(?:em|ex|ch|%)|larger|smaller|inherit|unset|revert")
_INVISIBLE = re.compile("[\u00ad\u034f\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}(?:[ ]?[A-Z0-9]{1,3})?\b")
_CARD = re.compile(r"(?<![\d.,])\d(?:[ -]?\d){12,18}(?![\d.,])")


# Words that come with a code to sign in
_SIGN_IN = re.compile(
    r"\b(?:verification|security|log-?in|sign-?in|authentication|one[- ]time|single[- ]use)"
    r" (?:code|pass(?:word|code)|pin)\b"
    r"|\bcode (?:de |d['\u2019 ])?(?:verification|securite|connexion|authentification)"
    r"|\b(?:code|mot de passe) a usage unique|\botp\b"
    r"|(?:sicherheits|anmelde|einmal|verifizierungs)-?(?:code|passwort|kennwort)"
    r"|\b(?:ihre|deine) tan\b"
    r"|(?:codigo|clave|contrasena) de (?:verificac|segur|un solo uso|inicio de sesion)"
    r"|codice di (?:verifica|sicurezza)|(?:codice|password) monouso"
    r"|(?:verificatie|beveiligings|inlog)code|eenmalige (?:inlog)?code"
)
# A booking or a door has one too, but only a code to sign in is gone after some minutes
_CODE = re.compile(
    r"\b(?:confirmation|access|temporary) code"
    r"|\bcode (?:de |d['\u2019 ])?(?:confirmation|validation|acces|temporaire)"
    r"|(?:bestatigungs|zugangs)-?code|codigo (?:de (?:confirmac|acces)|temporal)"
    r"|codice (?:di (?:conferma|accesso)|temporaneo)|(?:bevestigings|toegangs)code"
)
_BRIEF = re.compile(r"\bminut")
_DIGITS = re.compile(r"(?<![\d.,/])(?!20[23]\d\b)(?:\d{4,8}|\d{3}[ -]\d{3,4})(?![\d/]|[.,]\d)")
# The driver asks for this one
_PARCEL = re.compile(
    r"\b(?:deliver|parcel|package|courier|livr|colis|liefer|paket|entrega|paquete|repartidor"
    r"|consegn|pacco|corriere|bezorg|pakket)"
)


def holds_code(subject: str, text: str = "") -> bool:
    """Return if an email brings a code to sign in: nobody else has to see it."""
    start = fold(f"{subject}\n{text[:800]}")
    if _PARCEL.search(start):
        return False
    words = _SIGN_IN.search(start) or (_BRIEF.search(start) and _CODE.search(start))
    if not words:
        return False
    return bool(_DIGITS.search(start[max(0, words.start() - 150) : words.end() + 250]))


def harmless(text: object, limit: int = 200) -> str:
    """Return a text by a third party on one line, unable to hold a link or formatting.

    Alerts and dialogs understand Markdown: an email could otherwise slip a link into them.
    """
    plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", str(text or ""))
    plain = _URL.sub("", re.sub(r"</?[a-z][^>]*>", " ", plain, flags=re.IGNORECASE))
    plain = re.sub(r"[\\`*_\[\]<>|~#]", " ", _INVISIBLE.sub("", plain))
    return re.sub(r"\s+", " ", plain).strip()[:limit]


@dataclass(slots=True, frozen=True)
class _Box:
    """An open tag, and what keeps its text from being seen."""

    tag: str = ""
    gone: bool = False
    """Out of the page, with everything inside."""
    sizeless: bool = False
    """Written with a size of 0. A part inside can take a size again: many layouts do."""
    hidden: bool = False
    """Invisible. A part inside can show itself again."""

    @property
    def is_seen(self) -> bool:
        return not (self.gone or self.sizeless or self.hidden)


def _style(text: str) -> dict[str, str]:
    """Read a style attribute the way a browser does: the last value wins."""
    usual: dict[str, str] = {}
    important: dict[str, str] = {}
    for part in text.lower().split(";"):
        name, _, value = part.partition(":")
        value, mark, _ = value.partition("!")
        (important if mark else usual)[name.strip()] = value.strip()
    return usual | important


def _is_zero(value: str | None) -> bool:
    return bool(value and _ZERO.fullmatch(value))


def _box(parent: _Box, tag: str, attrs: dict[str, str | None]) -> _Box:
    """Work out if the text of a tag can be seen.

    What the reader of an email cannot see is left out: it is filler, or an attempt to
    talk to the AI behind the reader's back.
    """
    style = _style(attrs.get("style") or "")
    flat = _is_zero(style.get("max-height")) or _is_zero(style.get("height"))
    size = style.get("font-size") or (tag == "font" and attrs.get("size") and "medium") or ""
    visibility = style.get("visibility", "")
    return _Box(
        tag,
        gone=parent.gone
        or tag in _SKIP
        or "hidden" in attrs
        or style.get("display") == "none"
        or _is_zero(style.get("opacity"))
        or (flat and style.get("overflow", "").startswith("hidden")),
        sizeless=_is_zero(size)
        or (parent.sizeless and (not size or _RELATIVE.fullmatch(size) is not None)),
        hidden=visibility in ("hidden", "collapse") or (parent.hidden and visibility != "visible"),
    )


class _TextParser(HTMLParser):
    """Keep what the reader sees."""

    def __init__(self) -> None:
        """Start empty."""
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._open: list[_Box] = [_Box()]

    def _end(self, tags: set[str], limits: set[str], *, once: bool = False) -> None:
        """Close some tags, and the ones left open inside them, up to a limit."""
        for index in range(len(self._open) - 1, 0, -1):
            tag = self._open[index].tag
            if tag in tags:
                del self._open[index:]
                if once:
                    return
            elif tag in limits:
                return

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Open a tag."""
        if tag == "br" or tag in _BLOCK:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")
        if tag in _VOID:
            return
        if tag in _IMPLIED:
            self._end(*_IMPLIED[tag])
        # A browser keeps the first of two attributes with the same name
        self._open.append(_box(self._open[-1], tag, dict(reversed(attrs))))

    @override
    def handle_endtag(self, tag: str) -> None:
        """Close a tag."""
        limits = _CELLS
        if tag == "table":
            limits = set()
        elif tag in _TABLE_PARTS:
            limits = {"table"}
        self._end({tag}, limits, once=True)
        if tag in _BLOCK:
            self.parts.append("\n")

    @override
    def handle_data(self, data: str) -> None:
        """Keep visible text."""
        if self._open[-1].is_seen:
            self.parts.append(re.sub(r"\s+", " ", data))


def html_to_text(html: str) -> str:
    """Return the visible text of an HTML email."""
    parser = _TextParser()
    try:
        parser.feed(html)
        parser.close()
    except (ValueError, AssertionError) as err:
        _LOGGER.debug("Unusual HTML, falling back to a plain strip: %s", err)
        return re.sub(r"<[^>]+>", " ", html)
    return "".join(parser.parts)


def tidy(text: str) -> str:
    """Remove links, invisible characters and empty lines."""
    text = _URL.sub("", _INVISIBLE.sub("", text))
    text = re.sub(r"[^\S\n]+", " ", text.replace("\r", "\n"))
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def _part_text(part: EmailMessage) -> str:
    try:
        content = part.get_content()
    except LookupError, UnicodeError, ValueError:
        payload = part.get_payload(decode=True)
        content = payload.decode("utf-8", "replace") if isinstance(payload, bytes) else ""
    return content if isinstance(content, str) else ""


def _pdf_text(data: bytes) -> str:
    """Return the text layer of a PDF, empty when there is none."""
    # Imported here: most emails have no PDF
    from pypdf import PdfReader  # noqa: PLC0415
    from pypdf.errors import PyPdfError  # noqa: PLC0415

    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            return ""
        return "\n".join(page.extract_text() for page in reader.pages[:MAX_PDF_PAGES])
    except (
        PyPdfError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        OSError,
    ) as err:
        _LOGGER.debug("Unreadable PDF: %s", err)
        return ""
    except Exception as err:
        _LOGGER.debug("Unreadable PDF: %s", err)
        return ""


def message_text(message: EmailMessage, *, read_pdf: bool = False) -> str:
    """Return the text of an email, with its PDF attachments when asked."""
    plain: list[str] = []
    html: list[str] = []
    pdfs: list[tuple[str, bytes]] = []
    for part in message.walk():
        if part.is_multipart():
            continue
        kind = part.get_content_type()
        name = part.get_filename() or ""
        if kind == "application/pdf" or name.lower().endswith(".pdf"):
            data = part.get_payload(decode=True)
            if isinstance(data, bytes) and len(data) <= MAX_PDF_BYTES:
                pdfs.append((name, data))
        elif part.get_content_disposition() == "attachment":
            continue
        elif kind == "text/plain":
            plain.append(_part_text(part))
        elif kind == "text/html":
            html.append(_part_text(part))

    from_plain = tidy("\n".join(plain))
    from_html = tidy("\n".join(html_to_text(part) for part in html))
    # Some senders fill the plain part with "your mail app is too old"
    text = from_plain if len(from_plain) * 3 >= len(from_html) else from_html
    text = text[:MAX_TEXT]
    if read_pdf:
        for name, data in pdfs[:MAX_PDF_FILES]:
            if content := tidy(_pdf_text(data)):
                text += f"\n[PDF {name}]\n{content}"[:MAX_TEXT]
    return text


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2:
            value = value * 2 - 9 if value > 4 else value * 2
        total += value
    return total % 10 == 0


def mask_private(text: str) -> str:
    """Hide bank account and card numbers before an AI reads the text."""

    def card(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match[0])
        return "[card number]" if _luhn(digits) else match[0]

    return _CARD.sub(card, _IBAN.sub("[bank account]", text))


def header_text(raw: str | None) -> str:
    """Decode a header such as =?UTF-8?Q?...?=."""
    if not raw:
        return ""
    try:
        text = str(make_header(decode_header(raw)))
    except LookupError, UnicodeError, ValueError:
        text = raw
    return re.sub(r"\s+", " ", _INVISIBLE.sub("", text)).strip()
