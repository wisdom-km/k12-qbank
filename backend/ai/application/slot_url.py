"""Reject private and loopback base URLs before a slot is saved or probed."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urlsplit

_NETS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
)


def reject_base_url(url: str, *, development: bool, resolve: Callable[[str, int], list[str]] | None = None) -> str | None:
    """Return an error code, or None when the URL may be stored.

    Development may use http://127.0.0.1 for a local mock. Every other
    loopback, private, or metadata address is refused. DNS answers are checked
    too, so a public name that points at a private address does not pass.
    """
    parsed = urlsplit(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.username or parsed.password or not host or parsed.scheme not in {"https", "http"}:
        return "base_url_rejected"
    dev_loopback = development and parsed.scheme == "http" and host == "127.0.0.1"
    if parsed.scheme != "https" and not dev_loopback:
        return "base_url_rejected"
    if dev_loopback:
        return None
    addresses = _addresses(host, parsed.port or (443 if parsed.scheme == "https" else 80), resolve)
    if not addresses or any(_blocked(item) for item in addresses):
        return "base_url_rejected"
    return None


def _addresses(host: str, port: int, resolve: Callable[[str, int], list[str]] | None) -> list[str]:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        finder = resolve or _resolve
        try:
            return list(finder(host, port))
        except OSError:
            return []
    return [host]


def _resolve(host: str, port: int) -> list[str]:
    found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(item[4][0]) for item in found]


def _blocked(value: str) -> bool:
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return True
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return any(addr in net for net in _NETS)
