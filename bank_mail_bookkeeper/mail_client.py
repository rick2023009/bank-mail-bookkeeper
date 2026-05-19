from __future__ import annotations

import email
import imaplib
import re
from datetime import datetime, timedelta, timezone
from email.header import decode_header
from email.message import Message
from email.utils import parsedate_to_datetime, parseaddr
from html import unescape
from pathlib import Path
from typing import Iterable, List, Optional

from .models import AppConfig, BankRule, RawMail


def fetch_messages(config: AppConfig, rules: List[BankRule], limit: Optional[int] = None) -> List[RawMail]:
    if not config.imap_host or not config.imap_username or not config.imap_password:
        raise ValueError("IMAP credentials are missing. Fill .env before running 'run'.")

    max_messages = limit or config.max_messages
    client = imaplib.IMAP4_SSL(config.imap_host, config.imap_port)
    try:
        client.login(config.imap_username, config.imap_password)
        status, _ = client.select(config.imap_folder, readonly=True)
        if status != "OK":
            raise RuntimeError("Unable to open IMAP folder: {0}".format(config.imap_folder))

        search_args = ["ALL"]
        if config.search_days > 0:
            since_value = (datetime.now() - timedelta(days=config.search_days)).strftime("%d-%b-%Y")
            search_args = ["SINCE", since_value]

        status, data = client.uid("search", None, *search_args)
        if status != "OK":
            raise RuntimeError("IMAP search failed")

        message_uids = [uid for uid in data[0].split() if uid]
        if max_messages > 0:
            message_uids = message_uids[-max_messages:]

        results = []
        for uid in reversed(message_uids):
            status, fetched = client.uid("fetch", uid, "(RFC822)")
            if status != "OK":
                continue
            for part in fetched:
                if not isinstance(part, tuple) or len(part) < 2:
                    continue
                raw_mail = parse_eml_bytes(part[1])
                if _matches_any_rule(raw_mail, rules):
                    results.append(raw_mail)
        return results
    finally:
        try:
            client.close()
        except Exception:
            pass
        client.logout()


def load_eml_file(path: Path) -> RawMail:
    return parse_eml_bytes(path.read_bytes())


def parse_eml_bytes(payload: bytes) -> RawMail:
    message = email.message_from_bytes(payload)
    sender_text = _decode_header_value(message.get("From", ""))
    subject = _decode_header_value(message.get("Subject", ""))
    message_id = _decode_header_value(message.get("Message-ID", "")).strip() or _fallback_message_id(subject)

    received_at = _parse_message_date(message.get("Date"))
    sender_address = parseaddr(sender_text)[1].lower() or sender_text.lower()
    text_content = extract_text(message)

    return RawMail(
        message_id=message_id,
        sender=sender_address,
        subject=subject.strip(),
        received_at=received_at,
        text_content=text_content.strip(),
    )


def extract_text(message: Message) -> str:
    plain_parts = []
    html_parts = []

    if message.is_multipart():
        for part in message.walk():
            if part.get_content_maintype() == "multipart":
                continue
            disposition = str(part.get("Content-Disposition", "")).lower()
            if "attachment" in disposition:
                continue
            content = _decode_part(part)
            if not content:
                continue
            if part.get_content_type() == "text/plain":
                plain_parts.append(content)
            elif part.get_content_type() == "text/html":
                html_parts.append(_html_to_text(content))
    else:
        content = _decode_part(message)
        if message.get_content_type() == "text/html":
            html_parts.append(_html_to_text(content))
        else:
            plain_parts.append(content)

    if plain_parts:
        return "\n".join(part.strip() for part in plain_parts if part.strip())
    return "\n".join(part.strip() for part in html_parts if part.strip())


def _matches_any_rule(raw_mail: RawMail, rules: Iterable[BankRule]) -> bool:
    sender = raw_mail.sender.lower()
    subject = raw_mail.subject.lower()
    body = raw_mail.text_content.lower()

    for rule in rules:
        if rule.senders and not any(token in sender for token in rule.senders):
            continue
        if rule.subject_keywords and not any(token in subject for token in rule.subject_keywords):
            continue
        if rule.body_contains and not any(token in body for token in rule.body_contains):
            continue
        return True
    return False


def _decode_header_value(value: str) -> str:
    decoded = []
    for part, charset in decode_header(value):
        if isinstance(part, bytes):
            decoded.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(part)
    return "".join(decoded)


def _decode_part(part: Message) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        raw = part.get_payload()
        return raw if isinstance(raw, str) else ""

    charset = part.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace")


def _html_to_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\\1>", " ", html)
    text = re.sub(r"(?i)<br\\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def _parse_message_date(value: Optional[str]) -> datetime:
    if not value:
        return datetime.now(timezone.utc)

    parsed = parsedate_to_datetime(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _fallback_message_id(subject: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    safe_subject = re.sub(r"[^A-Za-z0-9]+", "-", subject).strip("-")[:32] or "mail"
    return "<{0}-{1}@local>".format(stamp, safe_subject.lower())
