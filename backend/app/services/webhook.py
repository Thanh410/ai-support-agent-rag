from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import ipaddress
import json
import logging
import socket
from typing import Any, Callable, Literal
from urllib.parse import urlsplit, urlunsplit

import httpcore
from httpcore._backends.sync import SyncStream
import httpx

from app.db import utc_now_iso
from app.schemas.chat import HandoffTicket, HandoffWebhookResponse

logger = logging.getLogger("support_agent.webhooks")

DNSResolver = Callable[[str, int], list[str]]

_BLOCKED_HOSTNAMES: frozenset[str] = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata",
        "metadata.google.internal",
        "metadata.goog",
        "instance-data",
        "instance-data.ec2.internal",
    }
)

_BLOCKED_SUFFIXES: tuple[str, ...] = (
    ".localhost",
    ".local",
    ".localdomain",
    ".internal",
    ".home.arpa",
    ".lan",
)

_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_AWS_META_V6 = ipaddress.ip_network("fd00:ec2::/32")


class WebhookValidationError(ValueError):
    """Raised when a webhook URL violates HTTPS or SSRF safety rules."""


class WebhookDeliveryError(RuntimeError):
    """Raised when live webhook delivery fails with a sanitized client-safe message."""


@dataclass(frozen=True)
class ValidatedWebhookTarget:
    """Validated public HTTPS webhook target with pre-resolved IP addresses pinned."""

    url: str
    hostname: str
    port: int
    host_header: str
    resolved_ips: tuple[str, ...]
    pinned_ip: str
    pinned_url: str


def _format_host_for_url(host: str) -> str:
    return f"[{host}]" if ":" in host else host


def _create_tcp_socket(family: int) -> socket.socket:
    return socket.socket(family, socket.SOCK_STREAM)


def _is_disallowed_ip(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _is_disallowed_ip(ip.ipv4_mapped)
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    ):
        return True
    if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NET:
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip in _AWS_META_V6:
        return True
    return False


def default_dns_resolver(hostname: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr and isinstance(sockaddr[0], str):
            ip_str = sockaddr[0].split("%", 1)[0]
            if ip_str not in ips:
                ips.append(ip_str)
    return ips


def resolve_and_validate_webhook_url(
    raw_url: str,
    *,
    dns_resolver: DNSResolver | None = None,
) -> ValidatedWebhookTarget:
    """Validate that raw_url is a safe public HTTPS endpoint and pin its resolved IPs."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise WebhookValidationError("Webhook URL must not be empty.")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise WebhookValidationError("Webhook URL must not contain whitespace.")

    try:
        parsed = urlsplit(cleaned)
    except ValueError as exc:
        raise WebhookValidationError("Webhook URL is malformed.") from exc

    if parsed.scheme.lower() != "https":
        raise WebhookValidationError("Webhook URL must use HTTPS.")

    if parsed.username is not None or parsed.password is not None:
        raise WebhookValidationError(
            "Webhook URL must not contain embedded credentials."
        )

    raw_hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not raw_hostname:
        raise WebhookValidationError("Webhook URL must include a valid hostname.")

    try:
        explicit_port = parsed.port
    except ValueError as exc:
        raise WebhookValidationError("Webhook URL contains an invalid port.") from exc
    port = explicit_port if explicit_port is not None else 443
    if port < 1 or port > 65535:
        raise WebhookValidationError("Webhook URL contains an invalid port.")

    if raw_hostname in _BLOCKED_HOSTNAMES or raw_hostname.endswith(_BLOCKED_SUFFIXES):
        raise WebhookValidationError(
            "Webhook target host is blocked (localhost, internal, or metadata domain)."
        )

    # 1. Check if hostname is directly an IP literal
    ip_literal: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    try:
        ip_literal = ipaddress.ip_address(raw_hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_disallowed_ip(ip_literal):
            raise WebhookValidationError(
                "Webhook target URL points to a disallowed private, loopback, or internal IP address."
            )
        canonical_ip = str(ip_literal)
        normalized_hostname = canonical_ip
        validated_ips: tuple[str, ...] = (canonical_ip,)
    else:
        try:
            normalized_hostname = raw_hostname.encode("idna").decode("ascii")
        except UnicodeError:
            raise WebhookValidationError(
                "Webhook URL must include a valid hostname."
            ) from None

        if normalized_hostname in _BLOCKED_HOSTNAMES or normalized_hostname.endswith(
            _BLOCKED_SUFFIXES
        ):
            raise WebhookValidationError(
                "Webhook target host is blocked (localhost, internal, or metadata domain)."
            )

        # 2. Resolve hostname ONCE and verify ALL returned IP addresses are public/global
        resolver = dns_resolver or default_dns_resolver
        try:
            resolved_ips = resolver(normalized_hostname, port)
        except Exception as exc:
            logger.warning(
                json.dumps(
                    {
                        "event": "webhook_dns_resolution_failed",
                        "hostname": normalized_hostname,
                        "internal_error": f"{type(exc).__name__}: {exc}",
                    }
                )
            )
            raise WebhookValidationError(
                "Webhook hostname could not be resolved."
            ) from None

        if not resolved_ips:
            raise WebhookValidationError(
                "Webhook hostname did not resolve to any IP address."
            )

        checked_ips: list[str] = []
        for ip_str in resolved_ips:
            try:
                ip_obj = ipaddress.ip_address(ip_str)
            except ValueError:
                raise WebhookValidationError(
                    "Webhook hostname resolved to an invalid network address."
                ) from None
            if _is_disallowed_ip(ip_obj):
                raise WebhookValidationError(
                    "Webhook target URL resolves to a disallowed private, loopback, or internal network address."
                )
            canonical = str(ip_obj)
            if canonical not in checked_ips:
                checked_ips.append(canonical)
        validated_ips = tuple(checked_ips)

    pinned_ip = validated_ips[0]
    host_part = _format_host_for_url(normalized_hostname)
    host_header = host_part if port == 443 else f"{host_part}:{port}"
    pinned_host_part = _format_host_for_url(pinned_ip)
    pinned_netloc = pinned_host_part if port == 443 else f"{pinned_host_part}:{port}"
    pinned_url = urlunsplit(("https", pinned_netloc, parsed.path or "/", parsed.query, ""))

    return ValidatedWebhookTarget(
        url=cleaned,
        hostname=normalized_hostname,
        port=port,
        host_header=host_header,
        resolved_ips=validated_ips,
        pinned_ip=pinned_ip,
        pinned_url=pinned_url,
    )


def validate_webhook_url(
    raw_url: str,
    *,
    dns_resolver: DNSResolver | None = None,
) -> str:
    """Validate that raw_url is a safe public HTTPS endpoint free of SSRF targets."""
    return resolve_and_validate_webhook_url(raw_url, dns_resolver=dns_resolver).url


class _PinnedIPNetworkBackend(httpcore.NetworkBackend):
    """Network backend that connects exclusively to pre-validated public IPs without DNS."""

    def __init__(self, allowed_ips: tuple[str, ...], allowed_port: int) -> None:
        if not allowed_ips:
            raise WebhookValidationError(
                "Webhook hostname did not resolve to any IP address."
            )
        canonical_ips: list[str] = []
        for ip_str in allowed_ips:
            try:
                ip_obj = ipaddress.ip_address(ip_str)
            except ValueError:
                raise WebhookValidationError(
                    "Webhook hostname resolved to an invalid network address."
                ) from None
            if _is_disallowed_ip(ip_obj):
                raise WebhookValidationError(
                    "Webhook target URL resolves to a disallowed private, loopback, or internal network address."
                )
            canonical = str(ip_obj)
            if canonical not in canonical_ips:
                canonical_ips.append(canonical)

        self._allowed_ips = tuple(canonical_ips)
        self._allowed_ip_set = frozenset(canonical_ips)
        self._allowed_port = allowed_port

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[tuple[int, int, int | bytes]] | None = None,
    ) -> httpcore.NetworkStream:
        normalized_host = host.strip("[]")
        if normalized_host not in self._allowed_ip_set or port != self._allowed_port:
            raise WebhookValidationError(
                "Blocked webhook connection attempt to an unpinned host or port."
            )

        # Connect directly to validated numeric IP sockets without ever re-invoking DNS.
        candidate_ips = [normalized_host] + [
            ip for ip in self._allowed_ips if ip != normalized_host
        ]
        last_exc: Exception | None = None

        for ip_str in candidate_ips:
            ip_obj = ipaddress.ip_address(ip_str)
            if _is_disallowed_ip(ip_obj):
                raise WebhookValidationError(
                    "Webhook target URL resolves to a disallowed private, loopback, or internal network address."
                )

            family = (
                socket.AF_INET6
                if isinstance(ip_obj, ipaddress.IPv6Address)
                else socket.AF_INET
            )
            sockaddr: tuple[Any, ...] = (
                (ip_str, port, 0, 0) if family == socket.AF_INET6 else (ip_str, port)
            )
            sock: socket.socket | None = None
            try:
                sock = _create_tcp_socket(family)
                if timeout is not None:
                    sock.settimeout(timeout)
                if local_address is not None:
                    sock.bind((local_address, 0))
                if socket_options is not None:
                    for option in socket_options:
                        sock.setsockopt(*option)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                sock.connect(sockaddr)
                return SyncStream(sock)
            except socket.timeout as exc:
                if sock is not None:
                    sock.close()
                last_exc = httpcore.ConnectTimeout(str(exc))
            except OSError as exc:
                if sock is not None:
                    sock.close()
                last_exc = httpcore.ConnectError(str(exc))

        if last_exc is not None:
            raise last_exc
        raise httpcore.ConnectError("Unable to connect to pinned webhook IP.")

    def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[tuple[int, int, int | bytes]] | None = None,
    ) -> httpcore.NetworkStream:
        raise WebhookValidationError(
            "Unix domain sockets are not permitted for webhook delivery."
        )


class _PinnedIPHTTPTransport(httpx.HTTPTransport):
    """HTTPS transport pinned to pre-validated public IP addresses with strict TLS."""

    def __init__(self, target: ValidatedWebhookTarget) -> None:
        ssl_context = httpx.create_ssl_context(verify=True, trust_env=False)
        self._pool = httpcore.ConnectionPool(
            ssl_context=ssl_context,
            max_connections=1,
            max_keepalive_connections=0,
            http1=True,
            http2=False,
            retries=0,
            network_backend=_PinnedIPNetworkBackend(
                allowed_ips=target.resolved_ips,
                allowed_port=target.port,
            ),
        )


def build_handoff_webhook_payload(
    ticket: HandoffTicket,
    *,
    target_type: Literal["n8n", "crm", "slack", "custom"] = "n8n",
    sent_at: str,
) -> dict[str, Any]:
    """Build a sanitized, integration-ready JSON payload for n8n, CRM, or Slack."""
    return {
        "event": "support.handoff.exported",
        "target_type": target_type,
        "sent_at": sent_at,
        "ticket": {
            "ticket_id": ticket.ticket_id,
            "session_id": ticket.session_id,
            "status": ticket.status,
            "priority": ticket.priority,
            "reason": ticket.reason,
            "summary": ticket.summary,
            "order_ref": ticket.order_ref,
            "session_title": ticket.session_title,
            "ai_draft_reply": ticket.ai_draft_reply,
            "approved_reply": ticket.approved_reply,
            "created_at": ticket.created_at,
            "resolved_at": ticket.resolved_at,
        },
    }


def dispatch_handoff_webhook(
    ticket: HandoffTicket,
    *,
    target_url: str | None = None,
    target_type: Literal["n8n", "crm", "slack", "custom"] = "n8n",
    timeout_seconds: float = 8.0,
    http_transport: httpx.BaseTransport | None = None,
    dns_resolver: DNSResolver | None = None,
) -> HandoffWebhookResponse:
    """Dispatch a handoff ticket webhook in safe sandbox mode or SSRF-checked HTTPS live mode."""
    sent_at = utc_now_iso()
    payload = build_handoff_webhook_payload(
        ticket, target_type=target_type, sent_at=sent_at
    )
    cleaned_url = (target_url or "").strip()

    if not cleaned_url:
        logger.info(
            json.dumps(
                {
                    "event": "handoff_webhook_dispatched",
                    "mode": "sandbox",
                    "ticket_id": ticket.ticket_id,
                    "target_type": target_type,
                    "delivered": True,
                }
            )
        )
        return HandoffWebhookResponse(
            ticket_id=ticket.ticket_id,
            mode="sandbox",
            delivered=True,
            status_code=200,
            target_url=None,
            message="Webhook payload simulated safely in sandbox mode (no external URL provided).",
            payload=payload,
            sent_at=sent_at,
        )

    target = resolve_and_validate_webhook_url(cleaned_url, dns_resolver=dns_resolver)
    transport = (
        http_transport
        if http_transport is not None
        else _PinnedIPHTTPTransport(target)
    )

    try:
        with httpx.Client(
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        ) as client:
            request = client.build_request(
                "POST",
                target.pinned_url,
                json=payload,
                headers={
                    "Host": target.host_header,
                    "Content-Type": "application/json",
                    "User-Agent": "SupportCopilot-Webhook/1.0",
                },
                extensions={"sni_hostname": target.hostname},
            )
            resp = client.send(request)
    except httpx.TimeoutException as exc:
        logger.warning(
            json.dumps(
                {
                    "event": "handoff_webhook_timeout",
                    "ticket_id": ticket.ticket_id,
                    "target_type": target_type,
                    "internal_error": f"{type(exc).__name__}: {exc}",
                }
            )
        )
        raise WebhookDeliveryError(
            "Webhook delivery timed out before receiving a response."
        ) from None
    except httpx.RequestError as exc:
        logger.warning(
            json.dumps(
                {
                    "event": "handoff_webhook_request_error",
                    "ticket_id": ticket.ticket_id,
                    "target_type": target_type,
                    "internal_error": f"{type(exc).__name__}: {exc}",
                }
            )
        )
        raise WebhookDeliveryError(
            "Webhook endpoint could not be reached. Please verify the HTTPS URL."
        ) from None

    if 300 <= resp.status_code < 400:
        logger.warning(
            json.dumps(
                {
                    "event": "handoff_webhook_redirect_blocked",
                    "ticket_id": ticket.ticket_id,
                    "status_code": resp.status_code,
                }
            )
        )
        raise WebhookValidationError(
            "Webhook redirects are blocked for security reasons."
        )

    delivered = 200 <= resp.status_code < 300
    msg = (
        f"Webhook delivered successfully (HTTP {resp.status_code})."
        if delivered
        else f"Webhook endpoint returned HTTP {resp.status_code}."
    )
    logger.info(
        json.dumps(
            {
                "event": "handoff_webhook_dispatched",
                "mode": "live",
                "ticket_id": ticket.ticket_id,
                "target_type": target_type,
                "status_code": resp.status_code,
                "delivered": delivered,
            }
        )
    )
    return HandoffWebhookResponse(
        ticket_id=ticket.ticket_id,
        mode="live",
        delivered=delivered,
        status_code=resp.status_code,
        target_url=target.url,
        message=msg,
        payload=payload,
        sent_at=sent_at,
    )
