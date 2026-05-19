# Bank Mail Bookkeeper

Python MVP for nightly bookkeeping from bank alert emails.

It pulls bank alert emails from IMAP, parses transaction fields with rule-based regexes, stores deduplicated rows in SQLite, and exports monthly Markdown/CSV files that match a ledger table format.

## What is included

- IMAP fetch with Python standard library
- Rule-based bank parser config in `config/banks.json`
- SQLite deduplication
- Markdown and CSV export
- Local `.eml` import for dry-run testing

## Quick start

1. Create `.env` from `.env.example` and fill in your IMAP credentials.
2. Edit `config/banks.json` so sender / subject / regex match your actual bank emails.
3. Test with local samples:

```bash
python3 -m unittest discover -s tests
python3 -m bank_mail_bookkeeper.cli import-eml sample_data/demo_bank_alert_1.eml sample_data/demo_bank_alert_2.eml
```

`import-eml` writes into `data/import-eml/` by default so sample runs do not touch real ledger exports. Add `--use-config-paths` only after your parser rules and `.env` are ready.

4. Run against IMAP:

```bash
python3 -m bank_mail_bookkeeper.cli run
```

## Notes

- The sample config is intentionally generic. Replace it with your real bank sender address, subject keywords, and extraction regex.
- Current MVP assumes each matched email contains one transaction alert. If a bank sends multi-row statements, add another regex pattern with `"multi_match": true`.
- For nightly scheduling on macOS, see `scripts/run_nightly.sh` as a starting point for `launchd` or `cron` integration.

## License

MIT
