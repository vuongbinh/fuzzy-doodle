"""Reading RSS feeds and downloading pages from the configured news sites only."""

import ipaddress
import socket
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

import httpx

from src.utils.helpers import setup_logger

MAX_REDIRECTS = 5

logger = setup_logger("news.fetch")


@dataclass(frozen=True)
class FeedItem:
    url: str
    title: str
    outlet: str
    published: str
    domains: tuple[str, ...]


def _published(value: str) -> str:
    try:
        return parsedate_to_datetime(value).date().isoformat()
    except (TypeError, ValueError):
        return ""


def parse_feed(xml: bytes, outlet: str, domains: tuple[str, ...]) -> list[FeedItem]:
    """Return the items of an RSS feed, or nothing if it is not valid XML."""
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        return []
    items = []
    for node in root.iter("item"):
        url = (node.findtext("link") or "").strip()
        if not url:
            continue
        items.append(
            FeedItem(
                url=url,
                title=(node.findtext("title") or "").strip(),
                outlet=outlet,
                published=_published((node.findtext("pubDate") or "").strip()),
                domains=domains,
            )
        )
    return items


def _problem(url: str, domains: Iterable[str], resolve: Callable) -> str | None:
    """Why this address must not or cannot be fetched, or None if it can."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
        if parts.scheme not in ("http", "https") or not host:
            return "Refused address"
        if not any(host == d or host.endswith(f".{d}") for d in domains):
            return "Refused address"
        try:
            addresses = [info[4][0] for info in resolve(host, port)]
        except OSError:
            return "Could not resolve"
        if addresses and all(
            ipaddress.ip_address(address).is_global for address in addresses
        ):
            return None
    except ValueError:
        pass
    return "Refused address"


def is_allowed_url(
    url: str, domains: Iterable[str], resolve: Callable = socket.getaddrinfo
) -> bool:
    """True for a web address on one of the domains that resolves publicly."""
    return _problem(url, domains, resolve) is None


def download(
    url: str,
    domains: Iterable[str],
    client: httpx.Client,
    max_bytes: int,
    resolve: Callable = socket.getaddrinfo,
) -> bytes | None:
    """Return the page body, or None if it is refused, missing or too large.

    Redirects are followed by hand so that every address is checked.
    """
    for _ in range(MAX_REDIRECTS + 1):
        problem = _problem(url, domains, resolve)
        if problem:
            logger.warning(f"{problem}: {url}")
            return None
        try:
            with client.stream("GET", url, follow_redirects=False) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers.get("location", ""))
                    continue
                if response.status_code != 200:
                    logger.warning(f"HTTP {response.status_code}: {url}")
                    return None
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        logger.warning(f"Page too large: {url}")
                        return None
                return bytes(body)
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            logger.warning(f"Download failed for {url}: {error}")
            return None
    logger.warning(f"Too many redirects: {url}")
    return None
