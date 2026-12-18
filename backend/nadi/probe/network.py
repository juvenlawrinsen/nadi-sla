"""Deadline-bound HTTP/1.1 measurements, pinned to validated DNS results."""

import asyncio
import ipaddress
import socket
import ssl
import time
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urljoin, urlsplit

from nadi.config import Settings

MAX_REDIRECTS = 3
REDIRECTS = {301, 302, 303, 307, 308}


@dataclass
class ProbeResult:
    is_up: bool = False
    status_code: int | None = None
    dns_ms: float = 0.0
    tcp_ms: float = 0.0
    tls_ms: float = 0.0
    ttfb_ms: float = 0.0
    total_ms: float | None = None
    tls_days_remaining: int | None = None
    tls_issuer: str | None = None
    error_type: str = "none"
    error_message: str | None = None


class ProbeError(Exception):
    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


def validate_public_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return validate_public_ip(str(ip.ipv4_mapped))
        if ip.scope_id or ip.is_site_local or ip.sixtofour or ip.teredo:
            return False
    return ip.is_global and not (
        ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local or ip.is_unspecified
    )


@lru_cache(maxsize=1)
def _ssl_context() -> ssl.SSLContext:
    return ssl.create_default_context()


def _certificate(writer: asyncio.StreamWriter, result: ProbeResult) -> None:
    cert = writer.get_extra_info("ssl_object").getpeercert()
    if cert.get("notAfter"):
        expiry = ssl.cert_time_to_seconds(cert["notAfter"])
        result.tls_days_remaining = int((expiry - time.time()) // 86400)
    issuer = dict(pair for group in cert.get("issuer", ()) for pair in group)
    result.tls_issuer = issuer.get("commonName") or issuer.get("organizationName")


async def _connect(addresses: list[tuple[int, tuple[str, int]]]) -> socket.socket:
    loop = asyncio.get_running_loop()
    for family, address in addresses:
        sock = socket.socket(family, socket.SOCK_STREAM)
        connected = False
        try:
            sock.setblocking(False)
            await loop.sock_connect(sock, address)
            connected = True
            return sock
        except OSError as exc:
            last_error = exc
        finally:
            if not connected:
                sock.close()
    raise last_error


async def _request(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, request: bytes, result: ProbeResult
) -> str | None:
    start = time.perf_counter()
    writer.write(request)
    await writer.drain()
    first = await reader.readexactly(1)
    result.ttfb_ms += (time.perf_counter() - start) * 1000
    status = (first + await reader.readline()).split()
    if len(status) < 2 or not status[0].startswith(b"HTTP/") or not status[1].isdigit():
        raise ProbeError("unknown", "Invalid HTTP status line")
    result.status_code = int(status[1])
    if result.status_code in REDIRECTS:
        for _ in range(100):
            line = await reader.readline()
            if not line.strip():
                break
            name, _, value = line.partition(b":")
            if name.lower() == b"location":
                return value.strip().decode("ascii")
    return None


async def _hop(
    url: str, headers: Mapping[str, str], settings: Settings, result: ProbeResult
) -> str | None:
    parsed = urlsplit(url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or "%" in parsed.hostname
    ):
        raise ProbeError("ssrf_blocked", "Invalid HTTP destination")
    secure = parsed.scheme == "https"
    port = parsed.port or (443 if secure else 80)
    host = parsed.hostname.encode("idna").decode("ascii")
    authority = f"[{host}]" if ":" in host else host
    if parsed.port:
        authority += f":{port}"
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    accept = headers.get("Accept", "*/*")
    if any(ord(c) < 32 or ord(c) == 127 for c in host + path + accept):
        raise ProbeError("ssrf_blocked", "Invalid HTTP request")
    request = (
        f"GET {path} HTTP/1.1\r\nHost: {authority}\r\n"
        f"User-Agent: NadiSLA-Observatory/1.0\r\nAccept: {accept}\r\nConnection: close\r\n\r\n"
    ).encode("ascii")

    loop = asyncio.get_running_loop()
    phase = "dns"
    sock = None
    writer = None
    result.status_code = result.tls_days_remaining = result.tls_issuer = None
    try:
        start = time.perf_counter()
        records = await asyncio.wait_for(
            loop.getaddrinfo(host, port, type=socket.SOCK_STREAM), settings.dns_timeout
        )
        result.dns_ms += (time.perf_counter() - start) * 1000
        if not records:
            raise ProbeError("dns_error", "No addresses returned")
        addresses = []
        for family, _, _, _, sockaddr in records:
            ip = str(sockaddr[0])
            if not validate_public_ip(ip):
                raise ProbeError("ssrf_blocked", "DNS returned a non-public address")
            addresses.append((int(family), (ip, port)))
        addresses.sort(key=lambda item: item[0] != socket.AF_INET)

        phase = "tcp"
        start = time.perf_counter()
        sock = await asyncio.wait_for(_connect(addresses), settings.tcp_timeout)
        result.tcp_ms += (time.perf_counter() - start) * 1000
        if secure:
            phase = "tls"
            context = _ssl_context()
            start = time.perf_counter()
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(sock=sock, ssl=context, server_hostname=host),
                settings.tls_timeout,
            )
            result.tls_ms += (time.perf_counter() - start) * 1000
            _certificate(writer, result)
        else:
            reader, writer = await asyncio.open_connection(sock=sock)
        phase = "http"
        return await asyncio.wait_for(
            _request(reader, writer, request, result), settings.http_timeout
        )
    except (asyncio.TimeoutError, OSError, asyncio.IncompleteReadError) as exc:
        kind = {"dns": "dns_error", "tcp": "tcp_refused", "tls": "tls_error", "http": "unknown"}
        if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
            kind["tcp"] = "tcp_timeout"
            message = "timeout"
        else:
            message = type(exc).__name__
        raise ProbeError(kind[phase], f"{phase}: {message}") from exc
    finally:
        if writer is not None:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 0.25)
            except (OSError, asyncio.TimeoutError):
                writer.transport.abort()
        elif sock is not None:
            sock.close()


async def probe_target(
    url: str,
    *,
    expected_status: int = 200,
    headers: Mapping[str, str] | None = None,
    settings: Settings | None = None,
) -> ProbeResult:
    config = settings or Settings()
    result = ProbeResult()

    async def follow() -> None:
        current = url
        for count in range(MAX_REDIRECTS + 1):
            location = await _hop(current, headers or {}, config, result)
            if not location:
                break
            if count == MAX_REDIRECTS:
                raise ProbeError("unknown", "Redirect limit exceeded")
            current = urljoin(current, location)

        result.total_ms = result.dns_ms + result.tcp_ms + result.tls_ms + result.ttfb_ms
        status = result.status_code or 0
        if status != expected_status:
            kind = (
                "http_5xx"
                if 500 <= status < 600
                else "http_4xx"
                if 400 <= status < 500
                else "unknown"
            )
            raise ProbeError(kind, f"HTTP {status}, expected {expected_status}")
        result.is_up = True

    try:
        await asyncio.wait_for(follow(), config.total_timeout)
    except ProbeError as exc:
        result.error_type, result.error_message = exc.kind, str(exc)
    except asyncio.TimeoutError:
        result.error_type, result.error_message = "unknown", "Total timeout"
    except (ValueError, UnicodeError) as exc:
        result.error_type, result.error_message = "unknown", type(exc).__name__
    return result
