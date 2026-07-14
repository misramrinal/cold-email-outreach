# Cold Email Outreach Script

Automates sending personalized job-outreach emails (with your resume attached)
to a list of HR contacts, using your Gmail account.

## Setup

1. **Install dependencies**

   ```powershell
   cd cold-email-outreach
   pip install -r requirements.txt
   ```

2. **Create a Gmail App Password** (do NOT use your real Gmail password):
   - Enable 2-Step Verification on your Google account: https://myaccount.google.com/security
   - Generate an App Password: https://myaccount.google.com/apppasswords
   - Choose "Mail" as the app, copy the 16-character password generated.

3. **Configure your settings**

   ```powershell
   copy .env.example .env
   ```

   Open `.env` and fill in:
   - `SENDER_EMAIL` — your Gmail address
   - `APP_PASSWORD` — the app password from step 2
   - `RESUME_PATH` — path to your resume PDF. By default this is
     `resume\MrinalResume.pdf`, so just drop your resume into the `resume`
     folder (create it if missing) and name it `MrinalResume.pdf`. You can
     also use a full absolute path instead if you'd rather keep the file
     elsewhere.
   - `DAILY_LIMIT` — how many emails to send per run (see limits below)
   - `DELAY_SECONDS` — pause between each email (20-30s recommended)

4. **Fill in your contacts**

   Edit `contacts_template.csv`, rename/save it as `contacts.csv`, with one row
   per HR contact:

   ```csv
   Name,Email,Company,Role
   Jane Doe,jane.doe@example.com,Example Corp,Backend Engineer
   ```

   Only `Name`, `Email`, and `Company` are required; `Role` is optional
   (falls back to "relevant" if blank).

5. **Customize the email template**

   Edit `email_template.txt`. The first line must start with `Subject:`.
   You can use `{name}`, `{company}`, and `{role}` placeholders anywhere in
   the subject or body — they'll be filled in per contact.

## LinkedIn link in the email

Set `LINKEDIN_URL` in `.env` to your LinkedIn profile URL. The template
includes `[LinkedIn]({linkedin_link})`, which renders as a clickable
"LinkedIn" hyperlink in the email (sent as HTML with a plain-text fallback
for clients that don't render HTML). Leave `LINKEDIN_URL` blank to leave
that link empty.

(Click tracking on this link was removed for now — it can be added back
later if you want to see who clicked.)

## Running it

**Always do a dry run first** to preview the emails without sending anything:

```powershell
python send_emails.py --dry-run
```

When you're happy with the output, send for real:

```powershell
python send_emails.py
```

The script tracks progress in `sent_log.csv`. If you stop it or it fails
partway through, just re-run it — it will skip anyone already marked
`sent` and only continue with the rest of your list.

## Important guardrails

- **Gmail sending limits**: personal Gmail accounts are capped at roughly
  500 emails/day, but new/unverified accounts get flagged much sooner.
  Keep `DAILY_LIMIT` around 50-80/day and spread a 100+ contact list over
  2-3 days to stay safe and avoid being flagged as spam.
- **Delay between sends**: 15-30 seconds is recommended. Sending too fast
  looks automated and increases spam-flag risk.
- **Deliverability**: avoid spammy subject lines (ALL CAPS, excessive
  punctuation, "free", etc.), and make sure your resume PDF isn't huge
  (under 1-2MB is safest).
- **Compliance**: unsolicited commercial email laws (e.g., CAN-SPAM) are
  generally lenient for individual, non-commercial job-seeking outreach,
  but always include your name and real contact info (already in the
  template), and don't email the same person repeatedly if they don't
  respond.
- **Data source**: make sure your list of 100+ HR contacts was gathered
  ethically (e.g., LinkedIn, company websites, public directories) rather
  than through scraping that violates a site's terms of service.
