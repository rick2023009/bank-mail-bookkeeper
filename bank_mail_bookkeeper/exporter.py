from __future__ import annotations

import csv
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import DefaultDict, Dict, Iterable, List

from .db import list_transactions

WEEKDAY_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def export_monthly_files(db_path: Path, output_dir: Path, export_basename: str) -> List[Path]:
    rows = list_transactions(db_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    grouped = defaultdict(list)
    for row in rows:
        grouped[row["date"][:7]].append(row)

    written_paths = []
    for month, month_rows in grouped.items():
        markdown_path = output_dir / "{0}_{1}.md".format(month, export_basename)
        csv_path = output_dir / "{0}_{1}.csv".format(month, export_basename)

        markdown_path.write_text(
            _render_month_markdown(month, month_rows, export_basename),
            encoding="utf-8",
        )
        written_paths.append(markdown_path)

        with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["日期", "星期", "时间", "商户", "金额", "币种", "银行", "备注"])
            for row in month_rows:
                writer.writerow(
                    [
                        row["date"],
                        _weekday_label(row["date"]),
                        row["time"],
                        row["merchant"],
                        row["amount"],
                        row["currency"],
                        row["bank_label"],
                        row["note"],
                    ]
                )
        written_paths.append(csv_path)

    return written_paths


def _render_month_markdown(month: str, month_rows: List[Dict[str, str]], export_basename: str) -> str:
    title = "{0} {1}".format(month, export_basename)
    currency_totals = _sum_amounts_by_currency(month_rows)
    banks = sorted({str(row["bank_label"]).strip() for row in month_rows if str(row["bank_label"]).strip()})
    largest_row = max(month_rows, key=lambda row: abs(Decimal(str(row["amount"]))))

    lines = [
        "---",
        "title: {0}".format(title),
        "date: {0}-01".format(month),
        "tags: [账单, 财务]",
        "month: {0}".format(month),
        "transaction_count: {0}".format(len(month_rows)),
        'net_amount: "{0}"'.format(_format_currency_totals(currency_totals)),
        "---",
        "",
        "## 月度摘要",
        "",
        "- 交易笔数：{0}".format(len(month_rows)),
        "- 净额合计：{0}".format(_format_currency_totals(currency_totals)),
        "- 时间范围：{0} 至 {1}".format(
            "{0} {1}".format(month_rows[0]["date"], month_rows[0]["time"]),
            "{0} {1}".format(month_rows[-1]["date"], month_rows[-1]["time"]),
        ),
        "- 涉及银行：{0}".format("、".join(banks) if banks else "未识别"),
        "- 最大单笔：{0} {1} · {2} · {3} {4}".format(
            _format_amount(Decimal(str(largest_row["amount"]))),
            largest_row["currency"],
            _escape_markdown(str(largest_row["merchant"])),
            largest_row["date"],
            largest_row["time"],
        ),
        "",
        "## 每日汇总",
        "",
        "| 日期 | 星期 | 笔数 | 净额 |",
        "|---|---|---:|---|",
    ]

    for date, day_rows in _group_rows_by_date(month_rows).items():
        lines.append(
            "| {0} | {1} | {2} | {3} |".format(
                date,
                _weekday_label(date),
                len(day_rows),
                _format_currency_totals(_sum_amounts_by_currency(day_rows)),
            )
        )

    lines.extend(
        [
            "",
            "## 交易明细",
            "",
            "| 日期 | 星期 | 时间 | 商户 | 金额 | 币种 | 银行 | 备注 |",
            "|---|---|---|---|---:|---|---|---|",
        ]
    )

    for row in month_rows:
        lines.append(
            "| {0} | {1} | {2} | {3} | {4} | {5} | {6} | {7} |".format(
                row["date"],
                _weekday_label(row["date"]),
                row["time"],
                _escape_markdown(str(row["merchant"])),
                _format_amount(Decimal(str(row["amount"]))),
                row["currency"],
                _escape_markdown(str(row["bank_label"])),
                _escape_markdown(str(row["note"])),
            )
        )

    return "\n".join(lines) + "\n"


def _group_rows_by_date(rows: Iterable[Dict[str, str]]) -> DefaultDict[str, List[Dict[str, str]]]:
    grouped: DefaultDict[str, List[Dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["date"])].append(row)
    return grouped


def _sum_amounts_by_currency(rows: Iterable[Dict[str, str]]) -> Dict[str, Decimal]:
    totals: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for row in rows:
        currency = str(row["currency"]).strip() or "UNKNOWN"
        totals[currency] += Decimal(str(row["amount"]))
    return dict(sorted(totals.items()))


def _format_currency_totals(totals: Dict[str, Decimal]) -> str:
    return " / ".join(
        "{0} {1}".format(_format_amount(amount), currency)
        for currency, amount in totals.items()
    )


def _format_amount(amount: Decimal) -> str:
    return "{0:.2f}".format(amount)


def _weekday_label(date_value: str) -> str:
    weekday = datetime.strptime(date_value, "%Y-%m-%d").weekday()
    return WEEKDAY_LABELS[weekday]


def _escape_markdown(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()
