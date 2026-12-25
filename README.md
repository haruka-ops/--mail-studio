# Mail Studio

A multilingual Streamlit app for multilingual email campaigns. The Chinese interface supports English, Spanish and Brazilian Portuguese drafts, optional inline images or attachments, per-recipient previews and test delivery.

## Streamlit Community Cloud

Deploy app.py on the main branch. The default mode uses an in-memory database per Streamlit session. Try language detection without a mailbox. Do not set MAIL_STUDIO_LOCAL on a hosted server. Never add mailbox credentials to the repository or shared secrets.

Connecting a mailbox sends credentials and message excerpts through the hosting server. Only use authorized accounts on trusted deployments. Network policies may prevent IMAP or SMTP connections. Refreshing or losing a session can reset drafts and duplicate protection. Check sent messages before retrying.

## Run locally

Use Python 3.11 or later. On macOS, double-click start.command or run the commands below.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
MAIL_STUDIO_LOCAL=1 .venv/bin/python -m streamlit run app.py --server.address=127.0.0.1
```

Configure a supported NetEase enterprise account with an app password. Use only an authorized mailbox. Check the TLS server names before connecting. Save a draft, scan Sent, verify language and recipient selections, and test delivery to yourself before confirming a batch.

## Privacy and limitations

For sensitive data use localhost only. Local mode has no multi-user isolation. A read-only IMAP scan requests up to 48 KiB per message over the last 90 days. Provider limits may shorten this period. Language and name guesses can be wrong. Same-domain recipients are filtered. Subject matches can exclude unrelated messages.

In local mode, drafts, images and delivery statuses including sender and recipient addresses are stored unencrypted in ~/.mail-studio/local.sqlite3. Protect this directory. Credentials are entered at runtime. Message bodies are processed in memory. Never commit local mail data. SMTP acceptance does not guarantee delivery. Review uncertain results before retrying.
