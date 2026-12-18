from __future__ import annotations

import ipaddress
import json
import logging
import socket
from typing import Any, Callable, Literal
from urllib.parse import urlsplit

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


def validate_webhook_url(
    raw_url: str,
    *,
    dns_resolver: DNSResolver | None = None,
) -> str:
    """Validate that raw_url is a safe public HTTPS endpoint free of SSRF targets."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise WebhookValidationError("Webhook URL must not be empty.")
    if any(ch.isspace() for ch in cleaned):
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

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise WebhookValidationError("Webhook URL must include a valid hostname.")

    try:
        port = parsed.port or 443
    except ValueError as exc:
        raise WebhookValidationError("Webhook URL contains an invalid port.") from exc
    if port < 1 or port > 65535:
        raise WebhookValidationError("Webhook URL contains an invalid port.")

    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(_BLOCKED_SUFFIXES):
        raise WebhookValidationError(
            "Webhook target host is blocked (localhost, internal, or metadata domain)."
        )

    # 1. Check if hostname is directly an IP literal
    ip_literal: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_disallowed_ip(ip_literal):
            raise WebhookValidationError(
                "Webhook target URL points to a disallowed private, loopback, or internal IP address."
            )
        return cleaned

    # 2. Resolve hostname and verify ALL returned IP addresses are public/global
    resolver = dns_resolver or default_dns_resolver
    try:
        resolved_ips = resolver(hostname, port)
    except Exception as exc:
        logger.warning(
            json.dumps(
                {
                    "event": "webhook_dns_resolution_failed",
                    "hostname": hostname,
                    "internal_error": f"{type(exc).__name__}: {exc}",
                }
            )
        )
        raise WebhookValidationError(
            "Webhook hostname could not be resolved."
        ) from None

    if not resolved_ips:
        raise WebhookValidationError("Webhook hostname did not resolve to any IP address.")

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

    return cleaned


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

    validated_url = validate_webhook_url(cleaned_url, dns_resolver=dns_resolver)

    client_kwargs: dict[str, Any] = {
        "timeout": httpx.Timeout(timeout_seconds),
        "follow_redirects": False,
    }
    if http_transport is not None:
        client_kwargs["transport"] = http_transport

    try:
        with httpx.Client(**client_kwargs) as client:
            resp = client.post(
                validated_url,
                json=payload,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "SupportCopilot-Webhook/1.0",
                },
            )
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
        target_url=validated_url,
        message=msg,
        payload=payload,
        sent_at=sent_at,
    )
