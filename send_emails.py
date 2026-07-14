"""
Cold email sender for job outreach.

Reads contacts from a CSV, personalizes a template email, attaches your
resume, and sends via Gmail SMTP with a delay between sends. Keeps a log
of who's already been emailed so you can safely re-run the script without
double-sending.

Setup:
    1. pip install -r requirements.txt
    2. Copy .env.example to .env and fill in your details (see .env.example
       for how to get a Gmail App Password).
    3. Fill in contacts.csv with columns: Name, Email, Company, Role
       (use contacts_template.csv as a starting point).
    4. Edit email_template.txt to your liking. First line must be
       "Subject: ..." followed by a blank line, then the body. Use
       [LinkedIn]({linkedin_link}) where you want a clickable "LinkedIn"
       link to appear (rendered as a real hyperlink in HTML clients, and
       as the plain URL in plain-text clients).
    5. Run: python send_emails.py
    6. Optional dry run (no emails actually sent, just previews):
       python send_emails.py --dry-run
"""

import argparse
import csv
import html
import os
import re
import smtplib
import sys
import time
from datetime import datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from dotenv import load_dotenv

SCRIPT_DIR = Path(__file__).resolve().parent
LOG_PATH = SCRIPT_DIR / "sent_log.csv"

# Matches Markdown-style links in the template, e.g. [LinkedIn](https://example.com)
MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def load_config():
    load_dotenv(SCRIPT_DIR / ".env")

    required = ["SENDER_EMAIL", "APP_PASSWORD", "RESUME_PATH", "CONTACTS_CSV", "TEMPLATE_PATH"]
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        sys.exit(
            f"Missing required settings in .env: {', '.join(missing)}\n"
            f"Copy .env.example to .env and fill it in first."
        )

    resume_path = Path(os.getenv("RESUME_PATH"))
    if not resume_path.is_absolute():
        resume_path = SCRIPT_DIR / resume_path
    if not resume_path.is_file():
        sys.exit(f"Resume not found at: {resume_path}")

    contacts_path = Path(os.getenv("CONTACTS_CSV"))
    if not contacts_path.is_absolute():
        contacts_path = SCRIPT_DIR / contacts_path
    if not contacts_path.is_file():
        sys.exit(f"Contacts CSV not found at: {contacts_path}")

    template_path = Path(os.getenv("TEMPLATE_PATH"))
    if not template_path.is_absolute():
        template_path = SCRIPT_DIR / template_path
    if not template_path.is_file():
        sys.exit(f"Email template not found at: {template_path}")

    return {
        "sender_email": os.getenv("SENDER_EMAIL"),
        "app_password": os.getenv("APP_PASSWORD"),
        "resume_path": resume_path,
        "contacts_path": contacts_path,
        "template_path": template_path,
        "daily_limit": int(os.getenv("DAILY_LIMIT", "80")),
        "delay_seconds": int(os.getenv("DELAY_SECONDS", "20")),
        "linkedin_url": os.getenv("LINKEDIN_URL", "").strip(),
    }


def load_template(template_path):
    text = template_path.read_text(encoding="utf-8")
    if not text.startswith("Subject:"):
        sys.exit('Template must start with a line like: "Subject: Your subject here"')
    first_line, _, body = text.partition("\n")
    subject = first_line[len("Subject:"):].strip()
    return subject, body.lstrip("\n")


def load_contacts(contacts_path):
    with open(contacts_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        required_cols = {"Name", "Email", "Company"}
        missing_cols = required_cols - set(reader.fieldnames or [])
        if missing_cols:
            sys.exit(f"contacts.csv is missing required columns: {', '.join(missing_cols)}")
        return [row for row in reader if row.get("Email", "").strip()]


def load_sent_emails():
    if not LOG_PATH.exists():
        return set()
    with open(LOG_PATH, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return {row["Email"].strip().lower() for row in reader if row.get("Status") == "sent"}


def log_result(email, name, company, status, error=""):
    file_exists = LOG_PATH.exists()
    with open(LOG_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["Timestamp", "Name", "Email", "Company", "Status", "Error"])
        writer.writerow([datetime.now().isoformat(timespec="seconds"), name, email, company, status, error])


def render_plain_body(body):
    """Markdown links [text](url) -> just the url, for plain-text email clients."""
    return MARKDOWN_LINK_RE.sub(lambda m: m.group(2), body)


def render_html_body(body):
    """Markdown links [text](url) -> real <a> tags, rest of the text HTML-escaped."""
    escaped = html.escape(body)

    def replace(match):
        text, url = html.escape(match.group(1)), html.escape(match.group(2))
        return f'<a href="{url}">{text}</a>'

    linked = MARKDOWN_LINK_RE.sub(replace, escaped)
    return linked.replace("\n", "<br>\n")


def build_message(sender_email, contact, subject_tpl, body_tpl, resume_path, linkedin_url):
    fields = {
        "name": contact.get("Name", "").strip() or "there",
        "company": contact.get("Company", "").strip() or "your company",
        "role": contact.get("Role", "").strip() or "relevant",
        "email": contact.get("Email", "").strip(),
        "linkedin_link": linkedin_url,
    }
    subject = subject_tpl.format(**fields)
    raw_body = body_tpl.format(**fields)
    plain_body = render_plain_body(raw_body)
    html_body = render_html_body(raw_body)

    msg = MIMEMultipart("mixed")
    msg["From"] = sender_email
    msg["To"] = fields["email"]
    msg["Subject"] = subject

    alt = MIMEMultipart("alternative")
    alt.attach(MIMEText(plain_body, "plain"))
    alt.attach(MIMEText(f'<div style="font-family:Arial,sans-serif;">{html_body}</div>', "html"))
    msg.attach(alt)

    with open(resume_path, "rb") as f:
        part = MIMEApplication(f.read(), Name=resume_path.name)
    part["Content-Disposition"] = f'attachment; filename="{resume_path.name}"'
    msg.attach(part)

    return msg, subject, plain_body


def main():
    parser = argparse.ArgumentParser(description="Send personalized cold emails with resume attached.")
    parser.add_argument("--dry-run", action="store_true", help="Preview emails without sending them.")
    args = parser.parse_args()

    config = load_config()
    subject_tpl, body_tpl = load_template(config["template_path"])
    contacts = load_contacts(config["contacts_path"])
    already_sent = load_sent_emails()

    pending = [c for c in contacts if c["Email"].strip().lower() not in already_sent]
    print(f"Loaded {len(contacts)} contacts, {len(already_sent)} already sent, {len(pending)} pending.")

    if not pending:
        print("Nothing to send. All contacts have already been emailed.")
        return

    batch = pending[: config["daily_limit"]]
    print(f"Sending up to {len(batch)} emails this run (daily limit: {config['daily_limit']}).")

    server = None
    if not args.dry_run:
        server = smtplib.SMTP_SSL("smtp.gmail.com", 465)
        server.login(config["sender_email"], config["app_password"])

    try:
        for i, contact in enumerate(batch, start=1):
            name = contact.get("Name", "").strip()
            email = contact.get("Email", "").strip()
            company = contact.get("Company", "").strip()

            try:
                msg, subject, body = build_message(
                    config["sender_email"],
                    contact,
                    subject_tpl,
                    body_tpl,
                    config["resume_path"],
                    config["linkedin_url"],
                )

                if args.dry_run:
                    print(f"\n[{i}/{len(batch)}] DRY RUN -> {email}\nSubject: {subject}\n{body}\n{'-'*60}")
                else:
                    server.sendmail(config["sender_email"], [email], msg.as_string())
                    log_result(email, name, company, "sent")
                    print(f"[{i}/{len(batch)}] Sent to {name} <{email}> ({company})")
                    if i < len(batch):
                        time.sleep(config["delay_seconds"])

            except Exception as exc:  # noqa: BLE001
                log_result(email, name, company, "failed", str(exc))
                print(f"[{i}/{len(batch)}] FAILED for {email}: {exc}")
    finally:
        if server is not None:
            server.quit()

    print("\nDone." if not args.dry_run else "\nDry run complete. No emails were sent.")


if __name__ == "__main__":
    main()
