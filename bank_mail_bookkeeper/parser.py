from __future__ import annotations

import hashlib
import re
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

from .models import BankRule, ParsedTransaction, RawMail


def parse_mail(raw_mail: RawMail, rules: List[BankRule], default_timezone: str) -> List[ParsedTransaction]:
    for rule in rules:
        if not _rule_matches_mail(rule, raw_mail):
            continue

        parsed_transactions = []
        for pattern in rule.patterns:
            matches = list(re.finditer(pattern.regex, raw_mail.text_content, flags=re.IGNORECASE | re.DOTALL))
            if not matches:
                continue
            if not pattern.multi_match:
                matches = matches[:1]

            for match in matches:
                groups = _clean_groups(match.groupdict())
                transaction_at = _parse_transaction_at(groups, rule.timezone or default_timezone, raw_mail.received_at)
                merchant = _clean_text(groups.get("merchant") or rule.label)
                amount = _parse_amount(groups.get("amount"))
                currency = _normalize_currency(groups.get("currency"), rule.currency)
                note = _build_note(rule, groups)
                dedupe_key = _build_dedupe_key(rule.id, transaction_at, amount, currency, merchant, groups)

                parsed_transactions.append(
                    ParsedTransaction(
                        bank_id=rule.id,
                        bank_label=rule.label,
                        message_id=raw_mail.message_id,
                        sender=raw_mail.sender,
                        subject=raw_mail.subject,
                        received_at=raw_mail.received_at,
                        transaction_at=transaction_at,
                        merchant=merchant,
                        amount=amount,
                        currency=currency,
                        note=note,
                        dedupe_key=dedupe_key,
                    )
                )

            if parsed_transactions:
                return parsed_transactions

    return []


def _rule_matches_mail(rule: BankRule, raw_mail: RawMail) -> bool:
    sender = raw_mail.sender.lower()
    subject = raw_mail.subject.lower()
    body = raw_mail.text_content.lower()

    if rule.senders and not any(token in sender for token in rule.senders):
        return False
    if rule.subject_keywords and not any(token in subject for token in rule.subject_keywords):
        return False
    if rule.body_contains and not any(token in body for token in rule.body_contains):
        return False
    return True


def _clean_groups(groups: Dict[str, Optional[str]]) -> Dict[str, str]:
    cleaned = {}
    for key, value in groups.items():
        cleaned[key] = _clean_text(value) if value is not None else ""
    return cleaned


def _parse_transaction_at(groups: Dict[str, str], timezone_name: str, fallback_received_at: datetime) -> datetime:
    date_value = groups.get("date", "")
    time_value = groups.get("time", "")
    datetime_value = groups.get("datetime", "")

    zone = ZoneInfo(timezone_name)
    if datetime_value:
        parsed = _parse_datetime_string(datetime_value)
        return parsed.replace(tzinfo=zone) if parsed.tzinfo is None else parsed.astimezone(zone)

    if time_value and time_value.count(":") == 1:
        time_value = "{0}:00".format(time_value)

    if not date_value:
        date_value = fallback_received_at.astimezone(zone).strftime("%Y-%m-%d")
    if not time_value:
        time_value = "00:00:00"

    parsed = _parse_datetime_string("{0} {1}".format(date_value, time_value))
    return parsed.replace(tzinfo=zone) if parsed.tzinfo is None else parsed.astimezone(zone)


def _parse_datetime_string(value: str) -> datetime:
    text = _clean_text(value).replace("年", "-").replace("月", "-").replace("日", "")
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d",
    ]
    for candidate in formats:
        try:
            return datetime.strptime(text, candidate)
        except ValueError:
            continue
    raise ValueError("Unsupported transaction datetime: {0}".format(value))


def _parse_amount(value: str) -> Decimal:
    cleaned = _clean_text(value).replace(",", "")
    match = re.search(r"-?\d+(?:\.\d{1,2})?", cleaned)
    if not match:
        raise ValueError("Unable to parse amount from: {0}".format(value))
    return Decimal(match.group(0))


def _normalize_currency(value: str, fallback: Optional[str]) -> str:
    raw = _clean_text(value or fallback or "CNY").upper()
    mapping = {
        "人民币": "CNY",
        "RMB": "CNY",
        "￥": "CNY",
        "美元": "USD",
    }
    return mapping.get(raw, raw)


def _build_note(rule: BankRule, groups: Dict[str, str]) -> str:
    card_last4 = groups.get("card_last4", "")
    if rule.note_template:
        note = rule.note_template.format(
            label=rule.label,
            card_last4=card_last4,
            note=groups.get("note", ""),
        ).strip()
        return note or "-"
    if groups.get("note"):
        return groups["note"]
    if card_last4:
        return "尾号{0}".format(card_last4)
    return rule.label or "-"


def _build_dedupe_key(
    bank_id: str,
    transaction_at: datetime,
    amount: Decimal,
    currency: str,
    merchant: str,
    groups: Dict[str, str],
) -> str:
    key = "|".join(
        [
            bank_id,
            transaction_at.isoformat(),
            str(amount),
            currency,
            merchant.lower(),
            groups.get("card_last4", ""),
        ]
    )
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _clean_text(value: Optional[str]) -> str:
    if value is None:
        return ""
    text = str(value).replace("\u3000", " ").replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    return text.strip(" \n\r\t:：")
