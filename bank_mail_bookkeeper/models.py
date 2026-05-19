from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import List, Optional


@dataclass(frozen=True)
class ExtractionPattern:
    name: str
    regex: str
    multi_match: bool = False


@dataclass(frozen=True)
class BankRule:
    id: str
    label: str
    enabled: bool
    senders: List[str]
    subject_keywords: List[str]
    body_contains: List[str]
    timezone: Optional[str]
    currency: Optional[str]
    note_template: str
    patterns: List[ExtractionPattern]


@dataclass(frozen=True)
class RawMail:
    message_id: str
    sender: str
    subject: str
    received_at: datetime
    text_content: str


@dataclass(frozen=True)
class ParsedTransaction:
    bank_id: str
    bank_label: str
    message_id: str
    sender: str
    subject: str
    received_at: datetime
    transaction_at: datetime
    merchant: str
    amount: Decimal
    currency: str
    note: str
    dedupe_key: str


@dataclass(frozen=True)
class AppConfig:
    project_dir: Path
    vault_root: Path
    timezone: str
    db_path: Path
    output_dir: Path
    bank_rules_path: Path
    export_basename: str
    imap_host: str
    imap_port: int
    imap_username: str
    imap_password: str
    imap_folder: str
    search_days: int
    max_messages: int
