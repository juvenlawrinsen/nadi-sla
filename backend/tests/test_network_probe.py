import asyncio
import socket
from collections.abc import AsyncIterator

import pytest

from nadi.config import Settings
from nadi.probe import network
from nadi.probe.network import probe_target, validate_public_ip


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.1",
        "172.16.0.1",
        "169.254.169.254",
        "192.168.1.1",
        "::1",
        "fe80::1",
        "fd00::1",
        "fc00::1",
        "::ffff:10.0.0.1",
        "224.0.0.1",
        "ff02::1",
        "0.0.0.0",
        "100.64.0.1",
        "::",
        "not-an-ip",
    ],
)
def test_blocked(address: str) -> None:
    assert not validate_public_ip(address)


def test_public() -> None:
    assert validate_public_ip("1.1.1.1")
    assert validate_public_ip("2606:4700:4700::1111")


async def test_mixed_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    async def mixed(*args: object, **kwargs: object) -> list[tuple[object, ...]]:
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 80)) for ip in ("1.1.1.1", "10.0.0.1")
        ]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", mixed)
    result = await probe_target("http://example.org/")
    assert result.error_type == "ssrf_blocked" and result.tcp_ms == 0


@pytest.fixture
async def server(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[str]:
    async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = await reader.readuntil(b"\r\n\r\n")
            assert b"User-Agent: NadiSLA-Observatory/1.0" in request
            path = request.split()[1]
            if path == b"/hang":
                await reader.read()
                return
            codes = {b"/fail": 503, b"/missing": 404}
            redirects = {b"/loop": "/loop", b"/redirect": "/", b"/private": "http://10.0.0.1/"}
            code = codes.get(path, 302 if path in redirects else 200)
            location = f"Location: {redirects[path]}\r\n" if path in redirects else ""
            await asyncio.sleep(0.01)
            writer.write(f"HTTP/1.1 {code} Test\r\n{location}\r\n".encode())
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    def allow_fixture(ip: str) -> bool:
        return ip == "127.0.0.1" or validate_public_ip(ip)

    monkeypatch.setattr(network, "validate_public_ip", allow_fixture)
    async with await asyncio.start_server(handler, "127.0.0.1", 0) as listener:
        yield f"http://127.0.0.1:{listener.sockets[0].getsockname()[1]}"
        await asyncio.sleep(0.02)


@pytest.mark.parametrize("path", ["/", "/redirect"])
async def test_phases(server: str, path: str) -> None:
    result = await probe_target(server + path)
    assert result.is_up and result.status_code == 200
    assert result.dns_ms > 0 and result.tcp_ms > 0 and result.ttfb_ms >= 5
    assert result.tls_ms == 0 and result.tls_days_remaining is None and result.tls_issuer is None
    assert result.total_ms == pytest.approx(result.dns_ms + result.tcp_ms + result.ttfb_ms)


@pytest.mark.parametrize(
    ("path", "error"),
    [
        ("/fail", "http_5xx"),
        ("/missing", "http_4xx"),
        ("/private", "ssrf_blocked"),
        ("/loop", "unknown"),
    ],
)
async def test_failure(server: str, path: str, error: str) -> None:
    result = await probe_target(server + path)
    assert not result.is_up and result.error_type == error
    if path == "/loop":
        assert result.error_message == "Redirect limit exceeded"


@pytest.mark.parametrize(
    ("http", "total", "message"), [(0.05, 1, "http: timeout"), (1, 0.05, "Total timeout")]
)
async def test_timeout(server: str, http: float, total: float, message: str) -> None:
    config = Settings(_env_file=None, http_timeout=http, total_timeout=total)
    result = await probe_target(server + "/hang", settings=config)
    assert result.error_type == "unknown" and result.error_message == message


async def test_tcp_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    async def timeout(*args: object) -> None:
        raise asyncio.TimeoutError

    monkeypatch.setattr(network, "_connect", timeout)
    assert (await probe_target("https://1.1.1.1")).error_type == "tcp_timeout"
