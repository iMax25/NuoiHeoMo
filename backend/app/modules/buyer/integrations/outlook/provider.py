from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal, Protocol
from urllib.parse import quote, urlparse

import httpx

from app.core.config import get_settings

MAX_DELTA_PAGES = 50


def validate_graph_url(url: str) -> str:
    """M-02: Prevent SSRF & Graph Bearer token exfiltration by strictly whitelisting Microsoft Graph host."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() != "graph.microsoft.com":
        raise ValueError("URL đồng bộ Microsoft Graph không hợp lệ (chỉ chấp nhận https://graph.microsoft.com).")
    if not parsed.path.startswith("/v1.0/"):
        raise ValueError("Đường dẫn Microsoft Graph API phải thuộc /v1.0/.")
    return url


@dataclass(frozen=True)
class OutlookAttachmentDTO:
    file_name: str
    content_type: str
    content_bytes: bytes


@dataclass(frozen=True)
class OutlookMessageDTO:
    internet_message_id: str
    graph_message_id: str
    direction: Literal["inbound", "outbound"]
    sender_email: str
    recipient_emails: list[str]
    subject: str | None
    body_preview: str | None
    occurred_at: datetime
    body_text: str | None = None
    attachments: tuple[OutlookAttachmentDTO, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class DeltaSyncResult:
    messages: list[OutlookMessageDTO] = field(default_factory=list)
    next_delta_link_inbox: str | None = None
    next_delta_link_sent: str | None = None


class OutlookMailProvider(Protocol):
    provider_name: str

    def fetch_delta(
        self,
        *,
        mailbox_email: str,
        delta_link_inbox: str | None,
        delta_link_sent: str | None,
        since_utc: datetime | None = None,
    ) -> DeltaSyncResult: ...


def _as_utc(dt: datetime) -> datetime:
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


class MicrosoftGraphProvider:
    """Production Microsoft Graph API delta sync provider (client credentials + company-approved Mail.Read)."""

    provider_name = "microsoft_graph"
    GRAPH_BASE = "https://graph.microsoft.com/v1.0"
    SELECT_FIELDS = (
        "id,internetMessageId,subject,bodyPreview,from,toRecipients,"
        "ccRecipients,receivedDateTime,sentDateTime"
    )

    def __init__(self, tenant_id: str, client_id: str, client_secret: str) -> None:
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret

    def _acquire_app_token(self) -> str:
        token_url = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"
        resp = httpx.post(
            token_url,
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "scope": "https://graph.microsoft.com/.default",
                "grant_type": "client_credentials",
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        return str(resp.json()["access_token"])

    @staticmethod
    def _parse_graph_message(
        item: dict, direction: Literal["inbound", "outbound"]
    ) -> OutlookMessageDTO | None:
        internet_id = (item.get("internetMessageId") or "").strip()
        graph_id = (item.get("id") or "").strip()
        if not internet_id:
            return None
        sender_email = (
            ((item.get("from") or {}).get("emailAddress") or {}).get("address") or ""
        ).strip().lower()
        recipients: list[str] = []
        for field_name in ("toRecipients", "ccRecipients"):
            for rec in item.get(field_name) or []:
                addr = ((rec.get("emailAddress") or {}).get("address") or "").strip().lower()
                if addr and addr not in recipients:
                    recipients.append(addr)

        raw_ts = item.get("receivedDateTime") if direction == "inbound" else item.get("sentDateTime")
        occurred_at = (
            datetime.fromisoformat(str(raw_ts).replace("Z", "+00:00")).astimezone(UTC)
            if raw_ts
            else datetime.now(UTC)
        )
        return OutlookMessageDTO(
            internet_message_id=internet_id,
            graph_message_id=graph_id,
            direction=direction,
            sender_email=sender_email,
            recipient_emails=recipients,
            subject=item.get("subject"),
            body_preview=item.get("bodyPreview"),
            occurred_at=occurred_at,
        )

    def _fetch_folder_delta(
        self,
        client: httpx.Client,
        mailbox_email: str,
        folder: Literal["inbox", "sentitems"],
        delta_link: str | None,
    ) -> tuple[list[OutlookMessageDTO], str | None]:
        direction: Literal["inbound", "outbound"] = "inbound" if folder == "inbox" else "outbound"
        encoded_mailbox = quote(mailbox_email.strip().lower(), safe="")
        url: str | None = (
            validate_graph_url(delta_link)
            if delta_link
            else (
                f"{self.GRAPH_BASE}/users/{encoded_mailbox}/mailFolders/{folder}/messages/delta"
                f"?$select={self.SELECT_FIELDS}&$top=50"
            )
        )
        collected: list[OutlookMessageDTO] = []
        next_delta: str | None = delta_link
        pages_fetched = 0

        while url and pages_fetched < MAX_DELTA_PAGES:
            validate_graph_url(url)
            pages_fetched += 1
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
            for item in data.get("value", []):
                if "@removed" in item:
                    continue
                parsed = self._parse_graph_message(item, direction)
                if parsed is not None:
                    collected.append(parsed)
            if "@odata.nextLink" in data:
                url = validate_graph_url(str(data["@odata.nextLink"]))
            else:
                if "@odata.deltaLink" in data:
                    next_delta = validate_graph_url(str(data["@odata.deltaLink"]))
                url = None

        return collected, next_delta

    def fetch_delta(
        self,
        *,
        mailbox_email: str,
        delta_link_inbox: str | None,
        delta_link_sent: str | None,
        since_utc: datetime | None = None,
    ) -> DeltaSyncResult:
        token = self._acquire_app_token()
        headers = {"Authorization": f"Bearer {token}"}
        with httpx.Client(headers=headers, timeout=20.0) as client:
            inbox_msgs, next_inbox = self._fetch_folder_delta(
                client, mailbox_email, "inbox", delta_link_inbox
            )
            sent_msgs, next_sent = self._fetch_folder_delta(
                client, mailbox_email, "sentitems", delta_link_sent
            )
        all_msgs = inbox_msgs + sent_msgs
        if since_utc is not None:
            cutoff = _as_utc(since_utc)
            all_msgs = [m for m in all_msgs if _as_utc(m.occurred_at) >= cutoff]
        return DeltaSyncResult(
            messages=all_msgs,
            next_delta_link_inbox=next_inbox,
            next_delta_link_sent=next_sent,
        )


class MockOutlookProvider:
    """In-memory sandbox Outlook provider for local dev & automated testing."""

    provider_name = "mock_sandbox"

    def __init__(self) -> None:
        self._mailboxes: dict[str, list[OutlookMessageDTO]] = {}

    def seed_messages(self, mailbox_email: str, messages: list[OutlookMessageDTO]) -> None:
        key = mailbox_email.strip().lower()
        self._mailboxes.setdefault(key, []).extend(messages)

    def clear(self) -> None:
        self._mailboxes.clear()

    def fetch_delta(
        self,
        *,
        mailbox_email: str,
        delta_link_inbox: str | None,
        delta_link_sent: str | None,
        since_utc: datetime | None = None,
    ) -> DeltaSyncResult:
        key = mailbox_email.strip().lower()
        msgs = list(self._mailboxes.get(key, []))
        if since_utc is not None:
            cutoff = _as_utc(since_utc)
            msgs = [m for m in msgs if _as_utc(m.occurred_at) >= cutoff]
        now_token = datetime.now(UTC).isoformat()
        return DeltaSyncResult(
            messages=msgs,
            next_delta_link_inbox=f"mock://inbox/{key}?cursor={now_token}",
            next_delta_link_sent=f"mock://sent/{key}?cursor={now_token}",
        )


_default_mock_provider = MockOutlookProvider()


def get_mock_outlook_provider() -> MockOutlookProvider:
    return _default_mock_provider


def get_outlook_provider() -> OutlookMailProvider:
    settings = get_settings()
    if (
        settings.entra_auth_mode == "oidc"
        and settings.entra_tenant_id
        and settings.entra_client_id
        and settings.entra_client_secret
    ):
        return MicrosoftGraphProvider(
            tenant_id=settings.entra_tenant_id,
            client_id=settings.entra_client_id,
            client_secret=settings.entra_client_secret,
        )
    return _default_mock_provider
