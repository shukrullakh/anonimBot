# AnonimBot

A Telegram bot for exchanging anonymous text messages through personal links. Built with Python 3.12+, aiogram 3, SQLAlchemy 2, and an asynchronous database driver. SQLite is the default database. PostgreSQL is available as an optional configuration.

## Features

- Register with `/start` and receive a unique personal link.
- Open another user's link to send them a text message.
- Receive anonymous notifications and reply through inline buttons.
- Browse sent and received messages with `/inbox`.
- Block and unblock contacts, and report incoming messages.
- Limit sending to five messages per user per 60 seconds and reject duplicate text to the same recipient within that window.
- Keep messages, links, blocks, and reports in the database across restarts.

The bot does not include Telegram user IDs in messages or button data. Users can still identify themselves in the text they choose to send. The database contains private message text and internal Telegram IDs, so restrict access to it.

## Requirements

- Python 3.12 or newer
- A Telegram bot token from [BotFather](https://t.me/BotFather)
- Internet access to install packages and connect to Telegram

## Setup on macOS or Linux

Open a terminal in the project directory. The following commands use the project-local virtual environment.

```bash
cd ~/Projects/anonimBot
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If the project already has a working `.venv`, skip the environment creation command. If another environment is active, run `deactivate` before activating the project environment.

Verify which Python is active and that the async dependencies are installed.

```bash
python -c "import sys; print(sys.executable)"
python -m pip show SQLAlchemy greenlet aiosqlite
python -c "import sqlalchemy.ext.asyncio; import greenlet; print('Async imports OK')"
```

The executable should be inside `~/Projects/anonimBot/.venv/`. A shell prompt that only says `(.venv)` does not identify which environment is active.

You can also run the project without activating the environment.

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python bot.py
```

## Configuration

Copy the example only if `.env` does not already exist.

```bash
cp -n .env.example .env
```

Edit `.env` and set your token locally.

```dotenv
BOT_TOKEN=your_bot_token_here
DATABASE_URL=
```

Keep the token out of source control and do not share it in chat or logs. On macOS and Linux, restrict access to the file with `chmod 600 .env`. Environment variables take precedence over values in `.env`.

An empty `DATABASE_URL` uses `anonim_bot.db` in the project directory. The bot creates tables on startup. Database files and `.env` are excluded by `.gitignore`.

## Run the bot

```bash
source .venv/bin/activate
python bot.py
```

The bot uses long polling. Press Ctrl+C to stop it. Run only one polling process per bot token. If Telegram reports a polling conflict, stop the other process using the same token.

## Using the bot

| Command | Purpose |
| --- | --- |
| `/start` | Register and display your personal link. |
| `/link` | Show your personal link again. |
| `/inbox` | Browse received and sent messages. Select a message to see it and its actions. |
| `/blocks` | List blocked contacts and remove a block. |
| `/cancel` | Cancel the current message draft. |

To try the full flow, use two Telegram accounts.

1. Open the bot with account A and run `/start`.
2. Open A's personal link with account B and send a text message.
3. Check that A receives an anonymous notification.
4. Select **Javob berish** to reply. B should receive the reply.
5. Use **Bloklash** to block the other contact. New messages in either direction should be rejected until the block is removed with `/blocks`.
6. Use **Shikoyat** on a received message to save a report.

Only text messages are supported, up to 2,000 characters. A blocked contact is identified internally, so the bot can enforce the block without displaying their Telegram ID.

## Review reports

The bot operator can review saved reports from the project directory.

```bash
python -m services.review_reports
```

This prints report timestamps, internal message references, and message text. Treat the output as private. Reports remain in the database until an operator manages them separately.

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests use temporary SQLite databases and a fake Telegram client. They cover registration, link lookup, message history, replies, access checks, blocking, reporting, rate limits, and handler flows. They do not require a real bot token or a Telegram connection.

## Troubleshooting

### `ImportError: ... 'greenlet' library is not installed`

SQLAlchemy's asyncio support needs `greenlet`. The project already declares `SQLAlchemy[asyncio]` in `requirements.txt`. This error often means the bot is running with a different Python environment from the one where dependencies were installed.

From the project directory, use its Python explicitly.

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c "import greenlet; import sqlalchemy.ext.asyncio; print('OK')"
.venv/bin/python bot.py
```

If you need to install the extra directly, quote it in zsh. Unquoted square brackets are interpreted as a filename pattern and can produce `zsh: no matches found`.

```bash
.venv/bin/python -m pip install 'SQLAlchemy[asyncio]>=2.0,<3'
```

### `BOT_TOKEN` is missing

Check that `.env` is in the project directory and contains a nonempty `BOT_TOKEN`. Do not print or share the token. An exported shell variable can override the file.

### The recipient did not receive a notification

The message is saved before notification delivery. The recipient can open `/inbox` to read it. The bot does not automatically retry failed notifications. Check that the recipient can still receive messages from the bot.

### Database errors

Check that the process can write to the project directory or the configured database location. Back up the database before changing its schema. Startup creates missing tables but does not apply schema migrations to existing tables.

## PostgreSQL

Install the optional driver and configure an asynchronous PostgreSQL URL.

```bash
python -m pip install -r requirements-postgres.txt
```

```dotenv
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/anonimbot
```

Use real credentials in the private `.env` file and URL-encode special characters in credentials. The database must already exist. Tables are created at startup. Moving existing SQLite data to PostgreSQL requires a separate migration. PostgreSQL is not covered by the default test suite.

## Project layout

```text
anonimBot/
├── bot.py                      # Startup, polling, and error handling
├── config.py                   # Environment configuration
├── handlers/                   # Telegram commands and conversation state
├── keyboards/                  # Inline keyboards and callback data
├── database/                   # SQLAlchemy models and async engine
├── services/                   # Messaging rules and report review
├── tests/                      # Offline automated tests
├── requirements.txt            # Default dependencies
├── requirements-postgres.txt   # Optional PostgreSQL driver
└── .env.example                # Configuration template
```

## Operational notes

This MVP is designed for one bot process. Rate-limit checks and writes are serialized within that process. Multiple replicas would need shared atomic rate limiting and database-level coordination. Draft state is held in memory and is lost on restart. Stored messages, links, blocks, and reports persist.

Restrict access to the database, backups, and environment file. SQLite stores message contents in plaintext. Establish a retention and moderation policy before deploying to real users.
