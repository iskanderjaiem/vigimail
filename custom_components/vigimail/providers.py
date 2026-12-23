"""Find the IMAP server behind an email address."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import html
import logging
import re

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

# The public directory Thunderbird uses. It only receives the part after the @.
_DIRECTORY = "https://autoconfig.thunderbird.net/v1.1/"


@dataclass(slots=True, frozen=True)
class Server:
    """Where to find a mailbox."""

    host: str
    port: int = 993
    security: str = "ssl"
    username: str = "email"
    """`email` for the whole address, `local` for the part before the @."""


class UnsupportedProviderError(Exception):
    """The provider refuses passwords, even app passwords."""


GMAIL = Server("imap.gmail.com")
_ICLOUD = Server("imap.mail.me.com")
_YAHOO = Server("imap.mail.yahoo.com")
_GMX_NET = Server("imap.gmx.net")
_GMX_COM = Server("imap.gmx.com")
_ORANGE = Server("imap.orange.fr")
_SFR = Server("imap.sfr.fr")

_SERVERS: dict[str, Server] = {
    "gmail.com": GMAIL,
    "googlemail.com": GMAIL,
    "icloud.com": _ICLOUD,
    "me.com": _ICLOUD,
    "mac.com": _ICLOUD,
    "ymail.com": _YAHOO,
    "rocketmail.com": _YAHOO,
    "aol.com": Server("imap.aol.com"),
    "orange.fr": _ORANGE,
    "wanadoo.fr": _ORANGE,
    "free.fr": Server("imap.free.fr"),
    "sfr.fr": _SFR,
    "neuf.fr": _SFR,
    "cegetel.net": _SFR,
    "laposte.net": Server("imap.laposte.net"),
    "bbox.fr": Server("imap4.bbox.fr"),
    "ik.me": Server("mail.infomaniak.com"),
    "gmx.de": _GMX_NET,
    "gmx.net": _GMX_NET,
    "gmx.at": _GMX_NET,
    "gmx.ch": _GMX_NET,
    "gmx.com": _GMX_COM,
    "gmx.fr": _GMX_COM,
    "gmx.es": _GMX_COM,
    "gmx.co.uk": _GMX_COM,
    "web.de": Server("imap.web.de"),
    "t-online.de": Server("secureimap.t-online.de"),
    "posteo.de": Server("posteo.de"),
    "mailbox.org": Server("imap.mailbox.org"),
    "libero.it": Server("imapmail.libero.it"),
    "fastmail.com": Server("imap.fastmail.com"),
    "fastmail.fm": Server("imap.fastmail.com"),
    "zoho.com": Server("imap.zoho.com"),
    "zoho.eu": Server("imap.zoho.eu"),
    "seznam.cz": Server("imap.seznam.cz"),
    "comcast.net": Server("imap.comcast.net"),
    "telenet.be": Server("imap.telenet.be"),
}
# Mail exchangers of companies and personal domains
_EXCHANGERS: dict[str, Server] = {
    "google.com": GMAIL,
    "googlemail.com": GMAIL,
    "icloud.com": _ICLOUD,
    "ovh.net": Server("ssl0.ovh.net"),
    "infomaniak.ch": Server("mail.infomaniak.com"),
    "infomaniak.com": Server("mail.infomaniak.com"),
    "gandi.net": Server("mail.gandi.net"),
    "messagingengine.com": Server("imap.fastmail.com"),
    "zoho.com": Server("imap.zoho.com"),
    "zoho.eu": Server("imap.zoho.eu"),
    "mailbox.org": Server("imap.mailbox.org"),
}
_OAUTH_ONLY = re.compile(
    r"^(outlook|hotmail|live|msn|passport|windowslive)\.[a-z.]+$"
    r"|(^|\.)(outlook\.com|protection\.outlook\.com|office365\.com)$"
)
_NO_IMAP = re.compile(r"^tuta(nota)?\.(com|de|io)$|^keemail\.me$")
# Proton Mail Bridge runs at home: only the person knows where
_BRIDGE = re.compile(r"^(proton(mail)?\.(com|me|ch)|pm\.me)$")
BRIDGE = Server("", 1143, "starttls")


def split_address(address: str) -> tuple[str, str]:
    """Return the local part and the domain."""
    local, _, domain = address.strip().rpartition("@")
    return local, domain.lower()


def known_server(domain: str) -> Server | None:
    """Return the server of a well known provider."""
    if _OAUTH_ONLY.search(domain):
        raise UnsupportedProviderError("oauth_only")
    if _NO_IMAP.match(domain):
        raise UnsupportedProviderError("no_imap")
    if _BRIDGE.match(domain):
        return BRIDGE
    if re.match(r"^yahoo\.[a-z.]+$", domain):
        return _YAHOO
    return _SERVERS.get(domain)


def password_style(server: Server) -> str:
    """Return which explanation about the password fits a server."""
    if server.host == GMAIL.host:
        return "google"
    if server.host == _ICLOUD.host:
        return "apple"
    if server.host == _YAHOO.host:
        return "yahoo"
    return "other"


def parse_directory(xml: str) -> Server | None:
    """Read the answer of the Thunderbird directory."""
    for block in re.findall(
        r"<incomingServer[^>]*type=\"imap\"[^>]*>(.*?)</incomingServer>", xml, re.S
    ):
        values = {
            tag: html.unescape(value.strip())
            for tag, value in re.findall(
                r"<(hostname|port|socketType|username)>([^<]+)</\1>", block
            )
        }
        methods = re.findall(r"<authentication>([^<]+)</authentication>", block)
        if methods and all(method.strip().lower() == "oauth2" for method in methods):
            continue
        host = values.get("hostname", "")
        if not re.fullmatch(r"[A-Za-z0-9.-]+", host) or not values.get("port", "").isdigit():
            continue
        security = {"SSL": "ssl", "STARTTLS": "starttls"}.get(values.get("socketType", "").upper())
        if security is None:
            continue
        username = "local" if "LOCALPART" in values.get("username", "").upper() else "email"
        return Server(host, int(values["port"]), security, username)
    return None


async def _ask_directory(hass: HomeAssistant, domain: str) -> Server | None:
    if not re.fullmatch(r"[a-z0-9.-]+", domain):
        return None
    try:
        async with asyncio.timeout(10):
            response = await async_get_clientsession(hass).get(_DIRECTORY + domain)
            if response.status != 200:
                return None
            return parse_directory(await response.text())
    except (TimeoutError, aiohttp.ClientError, UnicodeError) as err:
        _LOGGER.debug("The mail server directory did not answer: %s", err)
        return None


async def _mail_exchangers(domain: str) -> list[str]:
    """Return the servers that receive the mail of a domain."""
    try:
        import aiodns  # noqa: PLC0415 - ships with Home Assistant, but not guaranteed

        async with asyncio.timeout(10):
            resolver = aiodns.DNSResolver()
            if hasattr(resolver, "query_dns"):
                result = await resolver.query_dns(domain, "MX")
                hosts = [getattr(record.data, "exchange", None) for record in result.answer]
            else:
                hosts = [record.host for record in await resolver.query(domain, "MX")]
    except Exception as err:  # Only a hint: the person can type the server
        _LOGGER.debug("No mail exchanger found for %s: %s", domain, err)
        return []
    return [str(host).rstrip(".").lower() for host in hosts if host]


async def async_find_servers(hass: HomeAssistant, address: str) -> list[Server]:
    """Return the servers to try for an address, the most likely first."""
    _, domain = split_address(address)
    if server := known_server(domain):
        return [server]
    if server := await _ask_directory(hass, domain):
        return [server]
    for exchanger in await _mail_exchangers(domain):
        if _OAUTH_ONLY.search(exchanger):
            raise UnsupportedProviderError("oauth_only")
        parent = ".".join(exchanger.split(".")[-2:])
        if server := _EXCHANGERS.get(parent):
            return [server]
        if parent != domain and (server := await _ask_directory(hass, parent)):
            return [server]
    return [Server(f"imap.{domain}"), Server(f"mail.{domain}"), Server(domain)]
