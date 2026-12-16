"""Fail-closed AppLink callback authentication.

Source identity is forward-confirmed reverse DNS for applink.com.bd only.
URL tokens are separate 256-bit secrets. Host and Origin are never consulted.
"""

from __future__ import annotations

import logging
import re
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from hmac import compare_digest
from typing import Protocol

from fastapi import Request

from orderfit_mobile.applink.config import ApplinkSettings

_APPLINK_DOMAIN = "applink.com.bd"
_TOKEN_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_PATH_TOKEN_RE = re.compile(r"/[0-9a-fA-F]{32,}(?=/|$)")
_DNS_TIMEOUT_SECONDS = 2.0
_CACHE_TTL_SECONDS = 300.0
_NEGATIVE_TTL_SECONDS = 30.0
_CACHE_MAX = 256
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="applink-dns")
_cache_lock = threading.Lock()
_cache: dict[str, tuple[float, bool]] = {}


class DnsLookup(Protocol):
    def reverse(self, ip: str) -> str: ...

    def forward(self, hostname: str) -> set[str]: ...


class SystemDns:
    def reverse(self, ip: str) -> str:
        hostname, _aliases, _ips = socket.gethostbyaddr(ip)
        return hostname

    def forward(self, hostname: str) -> set[str]:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
        found: set[str] = set()
        for info in infos:
            sockaddr = info[4]
            if sockaddr:
                found.add(sockaddr[0])
        return found


def redacted_callback_path(path: str) -> str:
    return _PATH_TOKEN_RE.sub("/<redacted>", path)


def _scrub_log_value(value: object) -> object:
    if isinstance(value, str):
        return redacted_callback_path(value)
    rendered = str(value)
    if _PATH_TOKEN_RE.search(rendered):
        return redacted_callback_path(rendered)
    return value


class _TokenRedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _scrub_log_value(record.msg)
        if isinstance(record.args, tuple):
            args = record.args
            if record.name == "uvicorn.access" and len(args) == 5 and isinstance(args[2], str):
                # Uvicorn passes the request target, including query parameters, as argument 3.
                args = (*args[:2], args[2].partition("?")[0], *args[3:])
            record.args = tuple(_scrub_log_value(item) for item in args)
        elif isinstance(record.args, dict):
            record.args = {key: _scrub_log_value(value) for key, value in record.args.items()}
        return True


def install_log_redaction() -> None:
    redaction = _TokenRedactionFilter()
    for name in ("httpx", "httpcore", "uvicorn", "uvicorn.access", "uvicorn.error"):
        logger = logging.getLogger(name)
        if not any(isinstance(item, _TokenRedactionFilter) for item in logger.filters):
            logger.addFilter(redaction)


def hostname_is_applink(hostname: str) -> bool:
    host = hostname.strip().rstrip(".").lower()
    if not host or "@" in host or host.startswith(".") or ".." in host:
        return False
    if host == _APPLINK_DOMAIN:
        return True
    suffix = "." + _APPLINK_DOMAIN
    if not host.endswith(suffix):
        return False
    prefix = host[: -len(suffix)]
    labels = prefix.split(".")
    return all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)


def tokens_match(supplied: str, expected: str) -> bool:
    if not supplied or not expected:
        return False
    return compare_digest(sha256(supplied.encode()).digest(), sha256(expected.encode()).digest())


def configured_token(settings: ApplinkSettings, kind: str) -> str:
    field = {
        "sms_mo": "callback_sms_mo_token",
        "subscription_notification": "callback_subscription_token",
        "sms_delivery_report": "callback_delivery_report_token",
    }.get(kind)
    secret = getattr(settings, field, None) if field else None
    raw = secret.get_secret_value().strip() if secret is not None else ""
    return raw if _TOKEN_RE.fullmatch(raw) else ""


def peer_ip(request: Request) -> str:
    """Direct peer after the trusted proxy. Never read forwarding headers."""
    client = request.client
    host = client.host if client is not None else ""
    return host.strip()


def _cached(ip: str) -> bool | None:
    now = time.monotonic()
    with _cache_lock:
        item = _cache.get(ip)
        if item is None:
            return None
        expires, ok = item
        if expires <= now:
            _cache.pop(ip, None)
            return None
        return ok


def _remember(ip: str, ok: bool) -> None:
    ttl = _CACHE_TTL_SECONDS if ok else _NEGATIVE_TTL_SECONDS
    with _cache_lock:
        if len(_cache) >= _CACHE_MAX:
            _cache.clear()
        _cache[ip] = (time.monotonic() + ttl, ok)


def clear_dns_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _lookup(dns: DnsLookup, ip: str) -> bool:
    try:
        hostname = _executor.submit(dns.reverse, ip).result(timeout=_DNS_TIMEOUT_SECONDS)
    except Exception:
        return False
    if not isinstance(hostname, str) or not hostname_is_applink(hostname):
        return False
    try:
        addresses = _executor.submit(dns.forward, hostname).result(timeout=_DNS_TIMEOUT_SECONDS)
    except Exception:
        return False
    return ip in set(addresses or ())


def dns_confirms(request: Request, ip: str) -> bool:
    cached = _cached(ip)
    if cached is not None:
        return cached
    dns = getattr(request.app.state, "applink_dns", None)
    if dns is None:
        dns = SystemDns()
    ok = _lookup(dns, ip)
    _remember(ip, ok)
    return ok


def authorize(
    request: Request,
    settings: ApplinkSettings,
    kind: str,
    token: str,
    *,
    dns_bypass_ips: frozenset[str] = frozenset(),
) -> str | None:
    """Return a rejection reason, or None when the callback may be processed.

    ``dns_bypass_ips`` is a scoped per-call allow-list. A peer listed there may
    pass authentication without forward-confirmed reverse DNS. The caller must
    restrict this to a single endpoint and a single operational window; the
    constant-time secret check still runs first.
    """
    expected = configured_token(settings, kind)
    if not tokens_match(token, expected):
        return "token_rejected"
    ip = peer_ip(request)
    if not ip:
        return "peer_missing"
    if dns_confirms(request, ip):
        return None
    if ip in dns_bypass_ips:
        return None
    return "dns_rejected"
