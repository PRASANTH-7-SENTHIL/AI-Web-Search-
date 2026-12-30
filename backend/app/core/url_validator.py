"""Strict URL validation to mitigate SSRF against internal/private targets."""

import ipaddress
import socket
from urllib.parse import urlparse

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "0.0.0.0",
    "127.0.0.1",
    "::1",
    "metadata.google.internal",
    "metadata.goog",
}


def _is_blocked_ip(ip_obj: ipaddress._BaseAddress) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_public_url(raw_url: str) -> str:
    """Validate that a URL uses http/https and does not target private/internal hosts."""
    cleaned = raw_url.strip()
    parsed = urlparse(cleaned)

    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http and https URLs are allowed.")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ValueError("URL must include a valid hostname.")

    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise ValueError("URLs targeting localhost or internal networks are not permitted.")

    # Direct IP literal check
    try:
        ip_obj = ipaddress.ip_address(hostname)
        if _is_blocked_ip(ip_obj):
            raise ValueError("URLs targeting private, loopback, or reserved IP addresses are not permitted.")
        return cleaned
    except ValueError as exc:
        if "not permitted" in str(exc):
            raise

    # Best-effort DNS resolution check (skipped cleanly if offline/unresolvable during validation)
    try:
        addr_info = socket.getaddrinfo(hostname, None, proto=socket.IPPROTO_TCP)
        for info in addr_info:
            resolved_ip = ipaddress.ip_address(info[4][0])
            if _is_blocked_ip(resolved_ip):
                raise ValueError("URL resolves to a private or internal IP address, which is not permitted.")
    except socket.gaierror:
        pass

    return cleaned
