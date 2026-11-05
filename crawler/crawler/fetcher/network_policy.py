"""Public HTTP targets only, including redirects and DNS results."""

import ipaddress
import socket
from urllib.parse import urlsplit

import httpcore
import httpx


def validate_url(url: str, resolve: bool = False) -> list[str]:
    parsed = urlsplit(url)
    if (
        parsed.scheme not in ("https", "http")
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise ValueError("数据源仅支持不含用户名和密码的 HTTP/HTTPS 公网地址")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("禁止抓取本机或内网地址")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and not ip.is_global:
        raise ValueError("禁止抓取本机、内网或保留地址")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise ValueError("URL 端口无效") from exc
    if port not in (80, 443):
        raise ValueError("数据源仅支持 80 或 443 端口")
    if not resolve:
        return [host]
    addresses = list(
        dict.fromkeys(
            row[4][0] for row in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        )
    )
    if not addresses or any(
        not ipaddress.ip_address(addr).is_global for addr in addresses
    ):
        raise ValueError("数据源解析到了非公网地址")
    return addresses


class PublicNetworkBackend(httpcore.SyncBackend):
    def connect_tcp(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        # Resolve once and connect to the checked IP. TLS SNI is still the origin host.
        host = host.decode() if isinstance(host, bytes) else host
        host = f"[{host}]" if ":" in host else host
        addresses = validate_url(
            f'{"https" if port == 443 else "http"}://{host}:{port}', resolve=True
        )
        last_error = None
        for address in addresses:
            try:
                return super().connect_tcp(
                    address, port, timeout, local_address, socket_options
                )
            except (OSError, httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                last_error = exc
        raise httpcore.ConnectError(str(last_error))


def public_client(**kwargs) -> httpx.Client:
    if kwargs.pop("proxy", None):
        raise ValueError("受保护抓取暂不支持转发代理；请使用直接公网连接")
    transport = httpx.HTTPTransport(retries=1, trust_env=False)
    # Pinned httpx/httpcore versions; all actual sockets pass through this backend.
    transport._pool._network_backend = PublicNetworkBackend()
    return httpx.Client(transport=transport, trust_env=False, **kwargs)


def safe_get(client: httpx.Client, url: str, **kwargs) -> httpx.Response:
    for _ in range(6):
        validate_url(url)
        with client.stream("GET", url, follow_redirects=False, **kwargs) as response:
            if response.is_redirect:
                url = str(response.url.join(response.headers["location"]))
                kwargs.pop("params", None)
                # Do not forward arbitrary source credentials across origins.
                if urlsplit(str(response.url)).netloc != urlsplit(url).netloc:
                    kwargs["headers"] = {
                        key: value
                        for key, value in kwargs.get("headers", {}).items()
                        if key.lower() not in ("authorization", "cookie", "host")
                    }
                continue
            parts = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > 10 * 1024 * 1024:
                    raise ValueError("数据源响应超过 10MB 限制")
                parts.append(chunk)
            return httpx.Response(
                response.status_code,
                headers={
                    key: value
                    for key, value in response.headers.items()
                    if key.lower() not in ("content-encoding", "content-length")
                },
                content=b"".join(parts),
                request=response.request,
            )
    raise ValueError("数据源重定向次数过多")
