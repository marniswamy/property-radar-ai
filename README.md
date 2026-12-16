# Property Radar AI

Daily agent that searches ImmobilienScout24, filters, scores with AI,
deduplicates against a SQLite database, and emails only **new** matches.

## Pipeline

```mermaid
flowchart TD
    A[GitHub Actions 06:00] --> B[Search Agent - Playwright]
    B --> C[Filter Agent - rules]
    C --> D[Scoring Agent - GPT / heuristic]
    D --> E[(SQLite - seen listings)]
    E --> F[Email Agent - SMTP]
```

## Quick start

```bash
pip install -r requirements.txt
playwright install chromium
python main.py --demo   # offline test with sample data
python main.py          # live search
```

## Configuration

- Edit [configs/criteria.yaml](/Users/ayyappa/Documents/Workspace_AI/property-radar-ai/configs/criteria.yaml) — location, budget, rooms, area.
- Set `OPENAI_API_KEY` for GPT scoring (falls back to heuristic without it).
- Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `EMAIL_TO` for email.
  Without SMTP, the report is saved to `reports/latest.md`.

## GitHub Actions

[.github/workflows/daily-search.yml](/Users/ayyappa/Documents/Workspace_AI/property-radar-ai/.github/workflows/daily-search.yml) runs daily at 06:00 Berlin time.
Add the secrets above in repo Settings → Secrets → Actions.

## Tests

```bash
pytest -q
```

## Note on scraping

ImmobilienScout24 has bot detection. If live scraping is blocked,
the pipeline logs a warning and continues with 0 results.
Use `--demo` for offline development.
