"""Email agent: send new listings via SMTP (Gmail/Outlook).

Env vars:
  SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, EMAIL_TO
If SMTP is not configured, writes the report to reports/latest.md instead.
"""
from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

from services.storage import Listing

log = logging.getLogger(__name__)


def render_report(listings: list[Listing]) -> str:
    lines = ["# New matching houses\n"]
    for l in listings:
        extras = []
        if l.parking:
            extras.append("parking")
        if l.garden:
            extras.append("garden")
        if l.commute_min is not None:
            extras.append(f"{l.commute_min:.0f} min commute")
        lines.append(
            f"## {l.title} — score {l.score}\n"
            f"- **Price:** €{l.price_eur:,.0f} | **Rooms:** {l.rooms} | "
            f"**Area:** {l.area_sqm}m²\n"
            f"- **Location:** {l.location}\n"
            + (f"- **Extras:** {', '.join(extras)}\n" if extras else "")
            + f"- **Why:** {l.reason}\n"
            f"- **Link:** {l.url}\n"
        )
    return "\n".join(lines)


def run(listings: list[Listing], criteria: dict) -> bool:
    """Returns True if emailed, False if saved to file / nothing to send."""
    if not listings:
        log.info("No new listings — nothing to email")
        return False

    body = render_report(listings)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/latest.md").write_text(body, encoding="utf-8")

    host = os.getenv("SMTP_HOST")
    to_addr = os.getenv("EMAIL_TO") or criteria.get("email", {}).get("to", "")
    if not host or not to_addr:
        log.info("SMTP not configured — report saved to reports/latest.md")
        return False

    msg = EmailMessage()
    msg["Subject"] = f"{criteria.get('email', {}).get('subject_prefix', '')} {len(listings)} new houses"
    msg["From"] = os.getenv("SMTP_USER", "property-radar@localhost")
    msg["To"] = to_addr
    msg.set_content(body)

    port = int(os.getenv("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASS", ""))
        smtp.send_message(msg)
    log.info("Emailed %d listings to %s", len(listings), to_addr)
    return True
