# AnonimBot

A Telegram bot for exchanging anonymous text messages, photos, videos, GIFs, audio, stickers, and voice messages through personal links. Built with Python 3.12+, aiogram 3, SQLAlchemy 2, and an asynchronous database driver. SQLite is the default database. PostgreSQL is available as an optional configuration.

## Features

- Register with `/start` and receive a unique personal link.
- Open another user's link to send text, a photo, a video, a GIF, an audio track, a sticker, or a voice message.
- Choose Uzbek, Russian, or English from the language menu.
- Manage media, maintenance mode, and rate limits from an administrator panel.
- Receive anonymous notifications and reply through inline buttons.
- View a sender’s first name with Premium credits and the sender’s consent. No message history browser is available.
- Choose a Premium plan and set a unique username for a personal link.
- Block and unblock contacts, and report incoming messages.
- Limit sending to five messages per user per 60 seconds and reject duplicate text to the same recipient within that window.
- Keep messages, links, blocks, and reports in the database across restarts.

Telegram user IDs are visible to authorized admins in the private admin panel. They are not shared with other users. Users can still identify themselves in the text they choose to send. The database contains private message text and internal Telegram IDs, so restrict access to it.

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
ADMIN_IDS=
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
| `/premium` | View Premium status, request access, or set a username. |
| `/rank` | Show your position by total sent and received messages. |
| `/mode` | Premium shortcut to name-sharing preferences. |
| `/info` | Reply to an old bot-delivered message to view its shared first name. |
| `/help` or `/guide` | Read the bot guide. |
| `/gift1 <user_tg_id>` | Admin only. Gift one day of Premium. |
| `/gift7 <user_tg_id>` | Admin only. Gift seven days of Premium. |
| `/gift30 <user_tg_id>` | Admin only. Gift thirty days of Premium. |
| `/blocks` | List blocked contacts and remove a block. |
| `/cancel` | Cancel the current message draft. |
| `/settings` or `/language` | Select Uzbek, Russian, or English. |
| `/myid` | Show your own Telegram ID in your private chat. |
| `/admin` | Open bot management if your ID is in `ADMIN_IDS`. |

To try the full flow, use two Telegram accounts.

1. Open the bot with account A and run `/start`.
2. Open A's personal link with account B and send text, a photo, a video, a GIF, an audio track, a sticker, or a voice message.
3. Check that A receives an anonymous notification.
4. Select **Javob berish** to reply. B should receive the reply.
5. Use **Bloklash** to block the other contact. New messages in either direction should be rejected until the block is removed with `/blocks`.
6. Use **Shikoyat** on a received message to save a report.

Text messages can contain up to 2,000 characters. Photos and videos may include Telegram captions. Send photos and videos individually; albums are not supported as a single submission. A blocked contact is identified internally, so the bot can enforce the block without displaying their Telegram ID.

## Media handling

The bot sends photos, videos, GIFs, audio, stickers, and voice messages using Telegram's `file_id`. It does not download or store media bytes in the database. The database stores the file ID, media type, caption, and message metadata so replies and reports continue to work. Media remains hosted by Telegram. The bot sends a new message without forward attribution. Captions and the media itself may still contain identifying information supplied by the sender. A voice recording can reveal the speaker’s identity.

## Administrator setup

1. Open the bot in a private chat and run `/myid` using the account you want to authorize.
2. Add that number to `ADMIN_IDS` in your local `.env`. Separate multiple IDs with commas, for example `ADMIN_IDS=123456789,987654321`.
3. Restart the bot. Authorized accounts can open `/admin` or use the separate Admin button on the home screen.

The admin home contains **Users**, **Functions**, **Plans**, **Premium requests**, **Daily view credits**, and **General settings**.

**Users** shows total accounts, activity in the last 24 hours and 30 days, and active Premium subscriptions. Active counts use the last interaction within the respective rolling 24-hour or 30-day window. Activity tracking starts after this update and is refreshed at most every five minutes. Open Active users or Premium users for a paginated list. Select a Telegram ID to view its Premium expiry or gift 1, 7, or 30 days. Recent transactions show the activation source and duration. Older records use their original order time where an activation timestamp was unavailable.

**Functions** controls text, photos, video, GIF, audio, voice, stickers, replies, ranking, blocking, and separate name-viewing policies for new and old messages. Messaging functions can be Off, Everyone, or Premium only. New and old name viewing can each be Off or Premium only. The sender’s current global privacy choice applies to both. The first startup after this update sets the cutoff between old and new messages. Both inline and /info access enforce the policy for the message’s age. Restrictions are checked on the server when the action is used. The general media switch and maintenance mode still override sending. General settings also contains the per-minute rate limit. Changes are stored in the database. Admin access is checked on every settings update. Telegram group administrator status does not grant access to this private bot panel. If `ADMIN_IDS` is empty, nobody has admin access.

### Complimentary admin access

The Premium screen offers **Plans**, **Stars**, and **Request from admin**. A user can request complimentary access for a selected plan duration. An authorized admin approves or declines it under **/admin → Premium requests**, or from the notification sent to the admin. Approval adds the requested duration to existing access. No payment is collected by this request.

To show the contact button, set the public Telegram username in the private `.env` file and restart the bot.

```dotenv
ADMIN_USERNAME=your_admin_username
```

Keep `ADMIN_IDS` configured with the Telegram IDs authorized to approve requests. The username only controls the contact link and does not grant admin access. Admins should start the bot to receive request notifications. Requests remain available in the admin panel if a notification cannot be delivered.

### Telegram Stars

Open **/admin → Plans** to configure the duration and Stars price of each plan, or disable a plan. The initial durations are 1, 3, 7, and 30 days. The default prices are 10, 30, 70, and 300 Stars respectively, based on 10 Stars per day. Admins can change each price. A plan can be purchased once its Stars price is set and it is enabled. Enter `-` to clear the Stars price.

Users choose a plan, review the price and `/terms`, then agree and open a Telegram Stars invoice. The bot validates the payer, amount, currency, and invoice reference at pre-checkout. Premium activates only after Telegram sends a successful payment event. Repeated events do not extend access twice. A purchase adds its duration to any remaining Premium time.

Telegram requires Stars for digital goods and services sold inside bots. This bot does not offer card payments or manual card approval for new purchases. See [Telegram's digital payments guide](https://core.telegram.org/bots/payments-stars).

Users can open `/paysupport` to send a payment issue to the configured admins. Admins who have started the bot receive the ticket and can answer with `/supportreply <reference> <reply>`. Configure `ADMIN_IDS` before taking payments. Review and adapt the terms shown by `/terms` to your service before launch.

Payments and Telegram charge IDs are stored in `star_purchases`. Refunds are not automated. Operators must handle disputes and any refund through the Telegram Bot API and reconcile access in the database. Test the full payment flow in Telegram's dedicated test environment before accepting real payments.

Complimentary requests and legacy pending requests appear in **Premium requests**. New Stars purchases do not require admin approval.

### Admin gifts and first-name sharing

Only IDs listed in `ADMIN_IDS` can issue gifts. A gift extends an existing active subscription or starts a new one. The recipient may start the bot later if they have not used it yet. Telegram may prevent the notification until they start the bot. Check the numeric ID carefully before gifting.

### View credits and first-name consent

Premium users receive one view credit per UTC calendar day by default. Administrators can set the daily allocation under **/admin → Daily view credits** to 1, 3, 5, or unlimited. Unused credits expire at the next UTC midnight. Each active Premium user starts the day with the configured allowance, regardless of previous usage. Changing the limit applies immediately, counting views already made that day. Unlimited mode allows views without a daily cap.

Messages are sent immediately. By default, the sender's first name is hidden. In **Settings → Name and privacy**, any user can choose whether their current first name may be viewed on **all past and future messages**. Turning anonymity on hides the name on all messages, including previously viewed ones. It cannot erase a name already seen by someone. Premium users can also use `/mode` as a shortcut.

The new global choice starts disabled. Earlier consent for future messages is not automatically converted into permission to reveal names on past messages. Users must explicitly select the new all-message option to enable it.

A Premium recipient can tap **View first name** or reply to an older bot message with `/info`. Both check the sender's current choice and the admin's new/old message policies. Each view fetches the current first name from Telegram. The first successful view of a message costs one credit; reopening it is free. If Telegram cannot return the name, no credit is spent.

Previously delivered messages in Telegram remain usable. For an older message without a view button, tap **Reply** to get a view button in the reply prompt. The bot needs the original message record in this database. It cannot identify messages stored only in a different bot’s database. The message history browser and /inbox have been removed. Message records remain stored for replies and reports.

The bot never shares Telegram usernames or IDs through this feature. Message content and media can still identify their author.

### Usernames and privacy

A Premium username is a bot-specific link name, separate from the Telegram username. It must start with a letter and contain 5–20 ASCII letters, digits, or underscores. Names are case-insensitive. A small set of service names is reserved. The generated link uses the username directly as the start parameter, for example `https://t.me/YourBot?start=my_name`. Older `u_`-prefixed links and the original random link continue to work. The `u_` prefix is reserved for legacy links. Existing usernames starting with it use the original random link until renamed.

A chosen name remains reserved to its owner after a change or expiry to prevent old shared links from being reassigned to another person. A changed old username link stops resolving until its owner selects it again. The current username link continues to work after Premium expires, but changing the name requires active Premium.

Previously delivered messages remain visible in Telegram chats. Sending, replying, blocking, and reporting remain available without Premium.

The Premium and plan tables are created on startup. Existing messages and users are preserved. Back up the database before upgrading.

## Language selection

The bot supports Uzbek, Russian, and English. New users get a supported Telegram language when available, with English as the fallback for other reported languages. Existing users without a saved preference may see Uzbek until they select a language. Use `/settings` or `/language` to save a preference. Notifications and buttons use the recipient's saved language.

## Review reports

The bot operator can review saved reports from the project directory.

```bash
python -m services.review_reports
```

This prints report timestamps, internal message references, message types, and text or captions. Treat the output as private. Reports remain in the database until an operator manages them separately.

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests use temporary SQLite databases and a fake Telegram client. They cover registration, link lookup, view credits, consent, replies, access checks, blocking, reporting, rate limits, Premium expiry, unique usernames, Stars checkout validation and duplicate payment events, and handler flows. They do not require a real bot token or a Telegram connection.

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

The message is saved before notification delivery. The bot does not automatically retry failed notifications. Check that the recipient can still receive messages from the bot.

### Database errors

Check that the process can write to the project directory or the configured database location. Back up the database before changing its schema. Startup creates missing tables, including the media, preferences, and settings tables. It does not apply schema migrations to existing tables. Back up the database before upgrading.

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

### Message ranking

`/rank` shows your position by the sum of sent and received messages. Ties share a position. Users with no messages are not ranked. The start screen sends the personal link in a separate message. Message action keyboards include **My link**.

### Blocking

Under **Admin → Functions → Blocking**, choose Premium only or Off. The default is Premium only. Existing blocks remain in effect, and users can always remove their own blocks. The blocked list displays the message used to block, with a detail view and an unblock button. Blocks created before evidence tracking show that the original message was not saved.

New accounts use Uzbek by default. Existing language preferences are preserved and can be changed in Settings. GIFs and audio tracks are sent through Telegram's animation and audio types using file IDs. Admins can set GIF, Audio, and Ranking to Off, Everyone, or Premium only under Functions.

### Reports and moderation

When a recipient reports a message, configured admins receive a Telegram notification with a **Review report** button. Admins should start the bot to receive notifications. Pending reports can also be opened under **Admin → Reports**, including reports whose notifications could not be delivered.

Review the reported message and choose **Dismiss** or **Take action**. The action screen shows the sender's recent restriction history. Choose a daily limit of 0, 1, 10, or 20 and confirm **Apply restriction**. Restrictions last seven days from application and apply to all outgoing message types. A limit of zero prevents sending. Counts use the UTC calendar day, including messages sent earlier that day. A new restriction replaces the previous active limit. The latest ten restrictions are shown in the history. Review decisions and restrictions are stored in the database.
