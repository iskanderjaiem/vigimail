"""Read amounts and dates the way people write them."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import re
import unicodedata

_SPACES = " \u00a0\u202f\u2009\u2007"
_GROUP = rf"[{_SPACES}'’.,]"

# 1,00,000 / 1 234,56 / 1.234,56 / 1,234.56 / 1'234.50 / 23.99 / 12
NUMBER = (
    r"\d{1,2}(?:,\d{2})+,\d{3}(?:\.\d{1,2})?(?!\d)"
    rf"|\d{{1,3}}(?:{_GROUP}\d{{3}})+(?:[.,]\d{{1,4}})?(?!\d)"
    r"|\d+(?:[.,]\d{1,4})?"
)
NUMBER_RE = re.compile(rf"(?<![\d.,])({NUMBER})")
# 23€99, common on French bills
_SPLIT_CURRENCY_RE = re.compile(r"(?<!\d)(\d{1,6})\s?([€$£])\s?(\d{2})(?!\d)")

_CURRENCIES = {
    "€": "EUR",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "chf": "CHF",
    "fr.": "CHF",
    "zł": "PLN",
    "pln": "PLN",
    "kč": "CZK",
    "czk": "CZK",
    "ft": "HUF",
    "huf": "HUF",
    "₹": "INR",
    "inr": "INR",
    "₺": "TRY",
    "try": "TRY",
    "₴": "UAH",
    "uah": "UAH",
    "₪": "ILS",
    "ils": "ILS",
    "₩": "KRW",
    "krw": "KRW",
    "¥": "JPY",
    "jpy": "JPY",
    "cny": "CNY",
    "rmb": "CNY",
    "r$": "BRL",
    "brl": "BRL",
    "usd": "USD",
    "us$": "USD",
    "cad": "CAD",
    "aud": "AUD",
    "nzd": "NZD",
    "sek": "SEK",
    "nok": "NOK",
    "dkk": "DKK",
    "mad": "MAD",
    "dzd": "DZD",
    "tnd": "TND",
    "dt": "TND",
    "aed": "AED",
    "zar": "ZAR",
    "mxn": "MXN",
    "sgd": "SGD",
    "hkd": "HKD",
}
_DOLLARS = {"USD", "CAD", "AUD", "NZD", "SGD", "HKD", "MXN"}
_KRONOR = {"SEK", "NOK", "DKK", "ISK"}
_UNITS = {
    "%": "%",
    "kwh": "kWh",
    "mwh": "MWh",
    "wh": "Wh",
    "m³": "m³",
    "m3": "m³",
    "l": "L",
    "litres": "L",
    "liters": "L",
    "gb": "GB",
    "go": "GB",
    "mb": "MB",
    "mo": "MB",
    "km": "km",
    "mi": "mi",
    "kg": "kg",
    "h": "h",
    "min": "min",
}
CURRENCY_CODES = set(_CURRENCIES.values()) | _DOLLARS | _KRONOR
_SYMBOLS = {"EUR": "€", "GBP": "£", "USD": "$", "JPY": "¥", "INR": "₹", "BRL": "R$"}


# A price per kWh, per cubic metre... The hundredths are only sure in front of it
_PER = re.compile(
    r"^([^\W\d_]{1,8}\.?|[€£$¢]|c€)?\s?(?:ttc|ht|incl\.? vat|inkl\.? mwst)?\s?"
    r"(?:/|\b(?:par|per|pro|por|al|je|le)\b)\s?(kwh|mwh|m³|m3)(?![^\W\d_])"
)
_PER_UNITS = {"kwh": "kWh", "mwh": "MWh", "m³": "m³", "m3": "m³"}
_HUNDREDTHS = {"ct", "cts", "cent", "cents", "centimes", "centimos", "centesimi", "c€", "c", "¢"}


@dataclass(slots=True, frozen=True)
class Amount:
    """A number and its unit."""

    value: float
    unit: str | None = None
    hundredths: bool = False
    """Written in cents: `21,46 ct/kWh` is worth 0.2146 €."""


def decimal_separator(text: str) -> str | None:
    """Guess which character separates decimals in a text, from its two-digit cents."""
    commas = len(re.findall(r"\d,\d{2}(?!\d)", text))
    dots = len(re.findall(r"\d\.\d{2}(?![\d.])", text))
    if commas == dots:
        return None
    return "," if commas > dots else "."


def parse_number(written: str, decimal: str | None = None) -> float | None:
    """Turn a written number into a float. `decimal` settles 1,234 and 1.234."""
    digits = re.sub(rf"[{_SPACES}'’]", "", written)
    if not digits or not digits[0].isdigit():
        return None
    commas, dots = digits.count(","), digits.count(".")
    if commas and dots:
        # The last one separates the decimals
        point = "," if digits.rfind(",") > digits.rfind(".") else "."
        other = "." if point == "," else ","
        digits = digits.replace(other, "").replace(point, ".")
    elif commas + dots > 1:
        digits = digits.replace(",", "").replace(".", "")
    elif commas + dots == 1:
        mark = "," if commas else "."
        whole, _, cents = digits.partition(mark)
        thousands = len(cents) == 3 and whole != "0" and decimal != mark
        digits = whole + ("" if thousands else ".") + cents
    try:
        return float(digits)
    except ValueError:
        return None


def _rate(before: str, after: str, home_currency: str) -> tuple[str, bool] | None:
    """Return the unit of a price per kWh, and if it is written in cents."""
    match = _PER.match(after.strip(_SPACES).lower())
    if match is None:
        return None
    money, per = fold(match[1] or ""), _PER_UNITS[match[2]]
    if money in ("p", "pence"):
        return f"GBP/{per}", True
    if money in _HUNDREDTHS:
        return f"{home_currency}/{per}", True
    currency = _unit(before, money, home_currency)
    return (f"{currency}/{per}", False) if currency in CURRENCY_CODES else None


def _unit(before: str, after: str, home_currency: str) -> str | None:
    """Return the unit written next to a number."""
    after = after.strip(_SPACES).lower()
    before = before.strip(_SPACES).lower()
    if after.startswith("kr") or before.endswith("kr"):
        return home_currency if home_currency in _KRONOR else "SEK"
    after_word = re.match(r"[^\W\d_]+[³$.]?|[^\w\s]\$?", after)
    before_word = re.search(r"([^\W\d_]*\$|[^\W\d_]+\.?|[^\w\s])$", before)
    for word in (after_word, before_word):
        if word is None:
            continue
        written = word.group(0)
        if written == "$":
            return home_currency if home_currency in _DOLLARS else "USD"
        for candidate in (written, written.rstrip(".")):
            if candidate in _CURRENCIES:
                return _CURRENCIES[candidate]
            if word is after_word and candidate in _UNITS:
                return _UNITS[candidate]
        if word is after_word and after.startswith("m3"):
            return "m³"
    return None


def unit_near(text: str, start: int, end: int, home_currency: str) -> str | None:
    """Return the unit written next to a part of a text."""
    before = text[max(0, start - 6) : start]
    if rate := _rate(before, text[end : end + 24], home_currency):
        return rate[0]
    return _unit(before, text[end : end + 8], home_currency)


def parse_amount(
    written: str, *, decimal: str | None = None, home_currency: str = "EUR"
) -> Amount | None:
    """Read `23,99 €`, `$1,234.50`, `23€99`, `12 kWh`... None when it is not an amount."""
    written = written.strip()
    if split := _SPLIT_CURRENCY_RE.search(written):
        return Amount(float(f"{split[1]}.{split[3]}"), _unit("", split[2], home_currency))
    found = NUMBER_RE.findall(written)
    if len(found) != 1:
        return None
    match = NUMBER_RE.search(written)
    assert match is not None
    value = parse_number(match[1], decimal)
    if value is None:
        return None
    before, after = written[: match.start()], written[match.end() :]
    if rate := _rate(before, after, home_currency):
        unit, hundredths = rate
        return Amount(round(value / 100, 8) if hundredths else value, unit, hundredths)
    unit = _unit(before, after, home_currency)
    letters = sum(char.isalpha() for char in before + after)
    if unit is None and letters:
        # `12 december`, `Order 1234`: a text that holds a number
        return None
    if letters > 24:
        return None
    if re.search(r"[-−–]\s?[€$£]?\s?$", before):
        value = -value
    return Amount(value, unit)


_LIKE_ENGLISH = {"en", "he", "hi", "ja", "ko", "th", "zh"}
_POINT_FOR_THOUSANDS = {"da", "de", "es", "id", "it", "nl", "pt", "tr"}


def format_amount(value: float, unit: str | None, language: str) -> str:
    """Write an amount for a notification."""
    language = language.split("-", maxsplit=1)[0].lower()
    unit, _, per = (unit or "").partition("/")
    if unit in CURRENCY_CODES:
        # A price per kWh has more decimals than a bill
        text = f"{abs(value):,.5f}"
        text = text[:-3] + text[-3:].rstrip("0")
    else:
        text = f"{abs(value):,.3f}".rstrip("0").rstrip(".")
    english = language in _LIKE_ENGLISH
    if not english:
        thousands = "." if language in _POINT_FOR_THOUSANDS else "\u202f"
        text = text.replace(",", "\0").replace(".", ",").replace("\0", thousands)
    sign = "-" if value < 0 else ""
    if not unit:
        return sign + text
    symbol, per = _SYMBOLS.get(unit, unit), f"/{per}" if per else ""
    if unit in _SYMBOLS and (english or language == "nl"):
        return f"{sign}{symbol}{'' if english else '\u00a0'}{text}{per}"
    if unit == "%" and (english or language in ("it", "nl", "pt")):
        return f"{sign}{text}%"
    return f"{sign}{text}\u00a0{symbol}{per}"


def fold(text: str) -> str:
    """Lower case without accents, to compare what people wrote."""
    decomposed = unicodedata.normalize("NFKD", text.replace("\N{RIGHT SINGLE QUOTATION MARK}", "'"))
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


def squash(text: str) -> str:
    """Keep the letters and the digits alone, to compare in spite of the layout."""
    return re.sub(r"[\W_]+", "", fold(text))


# --------------------------------------------------------------------------- dates

_MONTHS = (
    "january janvier januar enero gennaio januari janeiro styczen stycznia leden ledna",
    "february fevrier februar febrero febbraio februari fevereiro luty lutego unor unora",
    "march mars marz maerz marzo maart marco marzec marca brezen brezna",
    "april avril abril aprile kwiecien kwietnia duben dubna",
    "may mai mayo maggio mei maio maj maja kveten kvetna",
    "june juin juni junio giugno junho czerwiec czerwca cerven cervna",
    "july juillet juli julio luglio julho lipiec lipca cervenec cervence",
    "august aout agosto augustus sierpien sierpnia srpen srpna",
    "september septembre septiembre settembre setembro wrzesien wrzesnia zari",
    "october octobre oktober octubre ottobre outubro pazdziernik pazdziernika rijen rijna",
    "november novembre noviembre novembro listopad listopada listopadu",
    "december decembre dezember diciembre dicembre dezembro grudzien grudnia prosinec prosince",
)
_MONTH_BY_NAME: dict[str, set[int]] = {}
for _number, _names in enumerate(_MONTHS, start=1):
    for _name in _names.split():
        _MONTH_BY_NAME.setdefault(_name, set()).add(_number)
        # jan, janv, fév, sept, déc...
        for _length in (3, 4):
            if len(_name) > _length:
                _MONTH_BY_NAME.setdefault(_name[:_length], set()).add(_number)


def is_month_name(word: str) -> bool:
    """Return if a word is the name of a month."""
    return fold(word).strip(".") in _MONTH_BY_NAME


_HOURS = re.compile(
    r"\d{1,2}(?:\s?[:h.]\s?\d{2})?\s?(?:uhr|uur|[ap]\.?m)(?![a-z])"
    r"|\d{1,2}\s?[:h]\s?\d{2}(?!\d)"
    r"|\d{1,2}\s?h(?![a-z])"
)


def date_agrees(written: str, value: date) -> bool | None:
    """Compare a date with how it was written. None when the text holds no full date.

    The text may give two dates, `12 to 14 March`: one of them is enough.
    """
    folded = _HOURS.sub(" ", fold(written))
    if iso := re.findall(r"(\d{4})-(\d{1,2})-(\d{1,2})", folded):
        wanted = (value.year, value.month, value.day)
        return any(tuple(map(int, one)) == wanted for one in iso)
    days = {int(day) for day in re.findall(r"(?<!\d)(\d{1,2})(?!\d)", folded)}
    years = {int(year) for year in re.findall(r"(?<!\d)(\d{4})(?!\d)", folded)}
    if years and value.year not in years:
        return False
    months = {
        number for word in re.findall(r"[a-z]+", folded) for number in _MONTH_BY_NAME.get(word, ())
    }
    # `9-13 January` is not the 9th of a 13th month
    marks = "/." if months else "/.\\-"
    numeric = re.search(rf"(\d{{1,2}})[{marks}](\d{{1,2}})(?:[{marks}](\d{{2,4}}))?(?!\d)", folded)
    if numeric:
        pair = {int(numeric[1]), int(numeric[2])}
        year = int(numeric[3]) if numeric[3] else None
        # `24-28/12/2026`: the year is further on
        elsewhere = bool(years) and year is not None and year < 100
        if elsewhere or len(days - {year}) > len(pair):
            return value.day in days and value.month in days
        if year is not None and year not in (value.year, value.year % 100):
            return False
        return pair == {value.day, value.month}
    if months and days:
        return value.month in months and value.day in days
    return None


_NAMED_DAYS = (
    # 24 December 2026, 1er janvier, 24. Dezember, 24 de diciembre de 2026
    re.compile(
        r"(?<!\d)(?P<a>\d{1,2})(?:er|st|nd|rd|th|\.)? (?:of |de )?(?P<month>[a-z]{3,})\.?"
        r"(?:,? (?:de )?(?P<year>\d{4}))?"
    ),
    # December 24th, 2026
    re.compile(
        r"\b(?P<month>[a-z]{3,})\.? (?P<a>\d{1,2})(?:st|nd|rd|th)?(?!\d)(?:,? (?P<year>\d{4}))?"
    ),
    re.compile(r"(?<!\d)(?P<year>\d{4})-(?P<b>\d{1,2})-(?P<a>\d{1,2})(?!\d)"),
    re.compile(
        r"(?<!\d)(?P<a>\d{1,2})(?P<mark>[./-])(?P<b>\d{1,2})(?P=mark)(?P<year>\d{4}|\d{2})(?!\d)"
    ),
    # Without a year: 24/12, or 24.12. as Germans write it. 9.30 may be an hour
    re.compile(r"(?<![\d/])(?P<a>\d{1,2})/(?P<b>\d{1,2})(?![\d/])"),
    re.compile(r"(?<![\d.])(?P<a>\d{1,2})\.(?P<b>\d{1,2})\.(?!\d)"),
)


def named_days(text: str, sent: date) -> set[date]:
    """Return the days that an email names. `9/10` may be two of them."""
    days: set[date] = set()
    folded = " ".join(fold(text).split())
    for pattern in _NAMED_DAYS:
        for match in pattern.finditer(folded):
            found = match.groupdict()
            day = int(found["a"])
            if month := found.get("month"):
                pairs = [(day, number) for number in _MONTH_BY_NAME.get(month, ())]
            else:
                other = int(found["b"])
                pairs = [(day, other), (other, day)]
            for one, number in pairs:
                year = int(found.get("year") or 0)
                if year and year < 100:
                    year += 2000
                try:
                    named = date(year or sent.year, number, one)
                    if not year and named < sent - timedelta(days=30):
                        named = named.replace(year=sent.year + 1)
                except ValueError:
                    continue
                days.add(named)
    return days


def names_day_after(text: str, sent: date, limit: date) -> bool:
    """Return if an email names a day that comes on or after a limit."""
    return any(day >= limit for day in named_days(text, sent))
