"""Build and send the morning headline email digest (Task 6).

The email body contains only headlines grouped by section (no summaries —
those live on the web dashboard, linked from the email). Sending goes over
Gmail SMTP (SMTP_SSL on port 465 in production), with `smtp` injectable so
tests can supply a fake client instead of hitting the network.
"""

from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formataddr
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from src.models import Digest

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=True,
)


def _format_date(dt) -> str:
    if dt is None:
        return ""
    return dt.strftime("%Y년 %m월 %d일")


def _subject_date(dt) -> str:
    if dt is None:
        return ""
    return f"{dt.month}월 {dt.day}일"


def build_email(digest: Digest, dashboard_url: str) -> tuple[str, str]:
    """Build the (subject, html_body) for the morning headline digest.

    Body lists each section's title followed by headline-only bullets (no
    summaries), a "오늘 소식 없음" note for sections with no items, and a
    link to the dashboard for full summaries.
    """
    subject = f"오늘의 소식 — {_subject_date(digest.generated_at)}"

    template = _env.get_template("email.html.j2")
    html = template.render(
        subject=subject,
        generated_date=_format_date(digest.generated_at),
        sections=digest.sections,
        dashboard_url=dashboard_url,
    )
    return subject, html


def send_email(
    subject: str,
    html: str,
    sender: str,
    app_password: str,
    recipient: str,
    smtp=smtplib.SMTP_SSL,
) -> None:
    """Send the HTML digest email over Gmail SMTP (or an injected fake).

    Builds a UTF-8 MIME message with proper Subject/From/To headers, logs
    in with `app_password`, and sends via `smtp`'s context-manager
    protocol (production: smtplib.SMTP_SSL("smtp.gmail.com", 465)).
    """
    message = MIMEMultipart("alternative")
    message["Subject"] = str(Header(subject, "utf-8"))
    message["From"] = formataddr((str(Header("오늘의 소식", "utf-8")), sender))
    message["To"] = recipient
    message.attach(MIMEText(html, "html", "utf-8"))

    with smtp("smtp.gmail.com", 465) as client:
        client.login(sender, app_password)
        client.sendmail(sender, recipient, message.as_string())
