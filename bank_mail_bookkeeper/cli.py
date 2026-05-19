from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path
from typing import List, Optional

from .config import load_app_config, load_bank_rules
from .db import init_db, insert_transactions
from .exporter import export_monthly_files
from .mail_client import fetch_messages, load_eml_file
from .models import AppConfig, BankRule, RawMail
from .parser import parse_mail


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        args.command = "run"

    project_dir = Path(__file__).resolve().parent.parent
    config = load_app_config(project_dir)
    rules = load_bank_rules(config.bank_rules_path)

    if args.command == "check-config":
        return handle_check_config(config, rules)
    if args.command == "export":
        return handle_export(config)
    if args.command == "import-eml":
        return handle_import_eml(
            config,
            rules,
            args.files,
            use_config_paths=args.use_config_paths,
            db_path_override=args.db_path,
            output_dir_override=args.output_dir,
        )
    if args.command == "run":
        return handle_run(config, rules, args.limit)

    parser.error("Unsupported command")
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Nightly bank-mail bookkeeping tool")
    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser("run", help="Fetch bank emails from IMAP and export ledgers")
    run_parser.add_argument("--limit", type=int, default=None, help="Override max IMAP messages to scan")

    import_parser = subparsers.add_parser("import-eml", help="Import local .eml samples for testing")
    import_parser.add_argument(
        "--use-config-paths",
        action="store_true",
        help="Write to the DB/output paths from .env instead of the default import-eml sandbox",
    )
    import_parser.add_argument("--db-path", help="Override SQLite path for this import run only")
    import_parser.add_argument("--output-dir", help="Override export directory for this import run only")
    import_parser.add_argument("files", nargs="+", help="Path(s) to .eml files")

    subparsers.add_parser("export", help="Export monthly Markdown and CSV from SQLite only")
    subparsers.add_parser("check-config", help="Print resolved config and loaded parser rules")
    return parser


def handle_check_config(config: AppConfig, rules: List[BankRule]) -> int:
    print("project_dir={0}".format(config.project_dir))
    print("db_path={0}".format(config.db_path))
    print("output_dir={0}".format(config.output_dir))
    print("bank_rules_path={0}".format(config.bank_rules_path))
    print("imap_host={0}".format(config.imap_host or "<missing>"))
    print("rules={0}".format(", ".join(rule.id for rule in rules) or "<none>"))
    return 0


def handle_export(config: AppConfig) -> int:
    init_db(config.db_path)
    paths = export_monthly_files(config.db_path, config.output_dir, config.export_basename)
    if not paths:
        print("No transactions available for export.")
        return 0

    print("Exported {0} file(s).".format(len(paths)))
    for path in paths:
        print(path)
    return 0


def handle_import_eml(
    config: AppConfig,
    rules: List[BankRule],
    files: List[str],
    use_config_paths: bool,
    db_path_override: Optional[str],
    output_dir_override: Optional[str],
) -> int:
    import_config = _build_import_config(config, use_config_paths, db_path_override, output_dir_override)
    init_db(import_config.db_path)
    raw_mails = [load_eml_file(Path(file_path)) for file_path in files]
    print("import_db_path={0}".format(import_config.db_path))
    print("import_output_dir={0}".format(import_config.output_dir))
    return _process_messages(import_config, rules, raw_mails)


def handle_run(config: AppConfig, rules: List[BankRule], limit: Optional[int]) -> int:
    init_db(config.db_path)
    raw_mails = fetch_messages(config, rules, limit=limit)
    return _process_messages(config, rules, raw_mails)


def _build_import_config(
    config: AppConfig,
    use_config_paths: bool,
    db_path_override: Optional[str],
    output_dir_override: Optional[str],
) -> AppConfig:
    if use_config_paths:
        db_path = _resolve_cli_path(db_path_override) if db_path_override else config.db_path
        output_dir = _resolve_cli_path(output_dir_override) if output_dir_override else config.output_dir
        return replace(config, db_path=db_path, output_dir=output_dir)

    sandbox_root = config.project_dir / "data" / "import-eml"
    db_path = _resolve_cli_path(db_path_override) if db_path_override else sandbox_root / "ledger.db"
    output_dir = _resolve_cli_path(output_dir_override) if output_dir_override else sandbox_root / "exports"
    return replace(config, db_path=db_path, output_dir=output_dir)


def _process_messages(config: AppConfig, rules: List[BankRule], raw_mails: List[RawMail]) -> int:
    parsed_transactions = []
    matched_messages = 0
    unmatched_messages = 0

    for raw_mail in raw_mails:
        transactions = parse_mail(raw_mail, rules, config.timezone)
        if transactions:
            matched_messages += 1
            parsed_transactions.extend(transactions)
        else:
            unmatched_messages += 1

    inserted, skipped = insert_transactions(config.db_path, parsed_transactions)
    exported_paths = export_monthly_files(config.db_path, config.output_dir, config.export_basename)

    print("messages_total={0}".format(len(raw_mails)))
    print("messages_matched={0}".format(matched_messages))
    print("messages_unmatched={0}".format(unmatched_messages))
    print("transactions_parsed={0}".format(len(parsed_transactions)))
    print("transactions_inserted={0}".format(inserted))
    print("transactions_skipped={0}".format(skipped))
    if exported_paths:
        print("exported_files={0}".format(len(exported_paths)))
        for path in exported_paths:
            print(path)
    else:
        print("exported_files=0")
    return 0


def _resolve_cli_path(value: str) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return (Path.cwd() / path).resolve()


if __name__ == "__main__":
    sys.exit(main())
