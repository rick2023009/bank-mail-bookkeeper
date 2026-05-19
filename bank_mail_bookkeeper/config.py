from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, List

from .models import AppConfig, BankRule, ExtractionPattern


def load_dotenv(path: Path) -> Dict[str, str]:
    loaded = {}
    if not path.exists():
        return loaded

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if value[:1] == value[-1:] and value[:1] in {"'", '"'}:
            value = value[1:-1]
        loaded[key] = value
        os.environ.setdefault(key, value)
    return loaded


def load_app_config(project_dir: Path) -> AppConfig:
    load_dotenv(project_dir / ".env")
    vault_root = project_dir.parent.parent

    timezone = os.getenv("TIMEZONE", "Asia/Shanghai")
    default_output_dir = vault_root / "30_来源" / "01_金融交易" / "数据"
    output_dir = _resolve_path(project_dir, os.getenv("OUTPUT_DIR"), default_output_dir)
    db_path = _resolve_path(project_dir, os.getenv("DB_PATH"), project_dir / "data" / "ledger.db")
    bank_rules_path = _resolve_path(
        project_dir,
        os.getenv("BANK_RULES_PATH"),
        project_dir / "config" / "banks.json",
    )

    return AppConfig(
        project_dir=project_dir,
        vault_root=vault_root,
        timezone=timezone,
        db_path=db_path,
        output_dir=output_dir,
        bank_rules_path=bank_rules_path,
        export_basename=os.getenv("EXPORT_BASENAME", "信用卡账单"),
        imap_host=os.getenv("IMAP_HOST", ""),
        imap_port=int(os.getenv("IMAP_PORT", "993")),
        imap_username=os.getenv("IMAP_USERNAME", ""),
        imap_password=os.getenv("IMAP_PASSWORD", ""),
        imap_folder=os.getenv("IMAP_FOLDER", "INBOX"),
        search_days=int(os.getenv("SEARCH_DAYS", "30")),
        max_messages=int(os.getenv("MAX_MESSAGES", "200")),
    )


def load_bank_rules(path: Path) -> List[BankRule]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    rules = []

    for raw_rule in payload.get("rules", []):
        patterns = []
        for index, pattern in enumerate(raw_rule.get("patterns", []), start=1):
            regex = pattern.get("regex", "").strip()
            if not regex:
                raise ValueError("Pattern regex must not be empty in banks.json")
            patterns.append(
                ExtractionPattern(
                    name=pattern.get("name", "pattern-{0}".format(index)),
                    regex=regex,
                    multi_match=bool(pattern.get("multi_match", False)),
                )
            )

        if not patterns:
            raise ValueError("Each bank rule must include at least one pattern")

        rules.append(
            BankRule(
                id=raw_rule["id"],
                label=raw_rule.get("label", raw_rule["id"]),
                enabled=bool(raw_rule.get("enabled", True)),
                senders=_lower_list(raw_rule.get("senders", [])),
                subject_keywords=_lower_list(raw_rule.get("subject_keywords", [])),
                body_contains=_lower_list(raw_rule.get("body_contains", [])),
                timezone=raw_rule.get("timezone"),
                currency=raw_rule.get("currency"),
                note_template=raw_rule.get("note_template", ""),
                patterns=patterns,
            )
        )

    return [rule for rule in rules if rule.enabled]


def _resolve_path(project_dir: Path, value: str, default_path: Path) -> Path:
    if not value:
        return default_path
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return (project_dir / path).resolve()


def _lower_list(values: List[str]) -> List[str]:
    return [str(value).strip().lower() for value in values if str(value).strip()]
