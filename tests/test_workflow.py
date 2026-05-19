from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bank_mail_bookkeeper.cli import _build_import_config
from bank_mail_bookkeeper.config import load_bank_rules
from bank_mail_bookkeeper.db import init_db, insert_transactions
from bank_mail_bookkeeper.exporter import export_monthly_files
from bank_mail_bookkeeper.mail_client import load_eml_file
from bank_mail_bookkeeper.models import AppConfig
from bank_mail_bookkeeper.parser import parse_mail


class WorkflowTest(unittest.TestCase):
    def test_sample_eml_import_and_export(self) -> None:
        project_dir = Path(__file__).resolve().parent.parent
        rules = load_bank_rules(project_dir / "config" / "banks.json")

        raw_mails = [
            load_eml_file(project_dir / "sample_data" / "demo_bank_alert_1.eml"),
            load_eml_file(project_dir / "sample_data" / "demo_bank_alert_2.eml"),
        ]

        transactions = []
        for raw_mail in raw_mails:
            transactions.extend(parse_mail(raw_mail, rules, "Asia/Shanghai"))

        self.assertEqual(len(transactions), 2)
        self.assertEqual(transactions[0].merchant, "财付通-拼多多")
        self.assertEqual(transactions[1].currency, "CNY")

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            db_path = temp_path / "ledger.db"
            output_dir = temp_path / "exports"

            init_db(db_path)
            inserted, skipped = insert_transactions(db_path, transactions)
            self.assertEqual(inserted, 2)
            self.assertEqual(skipped, 0)

            inserted_again, skipped_again = insert_transactions(db_path, transactions)
            self.assertEqual(inserted_again, 0)
            self.assertEqual(skipped_again, 2)

            written_paths = export_monthly_files(db_path, output_dir, "信用卡账单")
            self.assertEqual(len(written_paths), 2)

            markdown_content = (output_dir / "2026-04_信用卡账单.md").read_text(encoding="utf-8")
            self.assertIn("title: 2026-04 信用卡账单", markdown_content)
            self.assertIn("## 月度摘要", markdown_content)
            self.assertIn("- 交易笔数：2", markdown_content)
            self.assertIn("| 2026-04-04 | 周六 | 2 | 109.50 CNY |", markdown_content)
            self.assertIn(
                "| 2026-04-04 | 周六 | 20:43:28 | 财付通-拼多多 | 100.00 | CNY | Demo Bank | 信用卡尾号0293 |",
                markdown_content,
            )
            self.assertIn(
                "| 2026-04-04 | 周六 | 21:36:00 | 零食 | 9.50 | CNY | Demo Bank | 信用卡尾号0293 |",
                markdown_content,
            )

            csv_content = (output_dir / "2026-04_信用卡账单.csv").read_text(encoding="utf-8-sig")
            self.assertIn("日期,星期,时间,商户,金额,币种,银行,备注", csv_content)
            self.assertIn("2026-04-04,周六,20:43:28,财付通-拼多多,100.00,CNY,Demo Bank,信用卡尾号0293", csv_content)

    def test_import_eml_uses_sandbox_paths_by_default(self) -> None:
        project_dir = Path("/tmp/bank-mail-bookkeeper")
        config = AppConfig(
            project_dir=project_dir,
            vault_root=project_dir.parent,
            timezone="Asia/Shanghai",
            db_path=project_dir / "data" / "ledger.db",
            output_dir=project_dir / "exports",
            bank_rules_path=project_dir / "config" / "banks.json",
            export_basename="信用卡账单",
            imap_host="",
            imap_port=993,
            imap_username="",
            imap_password="",
            imap_folder="INBOX",
            search_days=30,
            max_messages=200,
        )

        sandbox_config = _build_import_config(
            config,
            use_config_paths=False,
            db_path_override=None,
            output_dir_override=None,
        )
        self.assertEqual(sandbox_config.db_path, project_dir / "data" / "import-eml" / "ledger.db")
        self.assertEqual(sandbox_config.output_dir, project_dir / "data" / "import-eml" / "exports")

        configured_config = _build_import_config(
            config,
            use_config_paths=True,
            db_path_override=None,
            output_dir_override=None,
        )
        self.assertEqual(configured_config.db_path, config.db_path)
        self.assertEqual(configured_config.output_dir, config.output_dir)


if __name__ == "__main__":
    unittest.main()
