# Telegram Movie & Series Search Bot

Production-ready Telegram bot providing inline movie/series search from a Telegram channel, with MongoDB indexing, Redis caching, FastAPI-based 24-hour verification, and a full admin panel.

**Stack:** Python 3.12+ • Aiogram 3.x • MongoDB • Redis • FastAPI

---

## Features

- **Inline Mode search** — `@YourMovieBot Avengers` in any chat or channel returns ranked results directly from MongoDB
- **Channel search** — users search from the configured movie channel
- **Movie / Series / Episode browsing** — seasons, episodes, quality (480p–2160p), language filtering
- **24-hour verification** — cryptographically secure single-use tokens + pluggable URL shortener + FastAPI callback validation
- **Required channel subscription** — forced-join check before content access
- **User commands** — `/start /search /movies /series /latest /trending /profile /verify /channels /subscription /request /requests /settings /language /help /cancel`
- **Admin panel** (`/admin`) — users, admins (owner / super_admin / moderator / broadcaster / support with granular permissions), channel search, content, indexer, broadcast (text/photo/video/document with audience targeting + confirmation + stats), pin manager, analytics, audit logs, settings, maintenance mode
- **Content indexer** — parses channel messages into metadata, duplicate detection, full/range re-index, progress tracking
- **Trending algorithm** — configurable weights (searches ×1, selections ×2, access ×3, recency bonus)
- **Rate limiting** — Redis-backed, per-user, configurable
- **Search engine** — case-insensitive, partial/exact/multi-word, whitespace normalization, year detection, ranking, pagination via inline offset
- **UI images** — configured via `file_id` in `config.py`, never stored in MongoDB
- **Backup** — daily/weekly/monthly rotation via `scripts/backup.sh`

---

## Quick Start

### 1. Configure

```bash
cp .env.example .env
# Edit .env: BOT_TOKEN, OWNER_ID, MONGODB_URI, REDIS_URL, WEBHOOK_* (if webhook mode)
```

UI images (optional) are set in `app/config.py` or via `.env` — use Telegram `file_id` values.

### 2. Run with Docker Compose

```bash
docker compose up -d
```

This starts the bot, MongoDB 7, Redis 7, and an optional daily backup job.

### 3. Run locally (polling mode)

```bash
pip install -r requirements.txt
python -m app.bot
```

### 4. Webhook mode

```bash
BOT_MODE=webhook WEBHOOK_URL=https://your-domain.com python -m app.bot
```

The FastAPI server exposes `/health` and the Telegram webhook path plus the verification endpoint.

---

## Verification Flow

```
User selects content
  → access check (ban → required channels → subscription → verification)
  → if unverified: generate secure token (secrets.token_urlsafe, 256-bit)
  → optional shortener wrap (SHORTENER_API_URL / SHORTENER_API_KEY)
  → user completes external verification
  → landing page POSTs /verify/callback/{token}?signature=HMAC(WEBHOOK_SECRET, token)
  → token consumed (single-use), 24h verification granted in MongoDB
```

Token validation requires the HMAC signature, so only your own server can complete verifications.

---

## Channel Setup

1. Create a channel, add the bot as admin
2. Enable **Channel Search** in channel settings
3. Pin a message: `Search: @YourMovieBot Movie Name`
4. Users type `@YourMovieBot <query>` in the channel → inline results appear

---

## Admin Panel

`/admin` (owner + authorized admins only).

| Section | Capabilities |
|---|---|
| 👥 Users | Search, ban (1h–permanent), unban, subscription grant/remove, verification grant/reset, notes |
| 🛡️ Admins | Add/remove with roles (owner, super_admin, moderator, broadcaster, support) and permissions |
| 📢 Channel Search | Add channels, enable/disable search and inline search per channel |
| 🔄 Indexer | Full re-index, range re-index, stop, live stats |
| 📢 Broadcast | Text/photo/video/document → audience (all/active/verified/subscribed/selected) → confirmation → stats |
| 📌 Pin Manager | Pin/unpin in chats where the bot has permission |
| 📊 Analytics | Users, content counts, searches/24h, trending, broadcast stats, command counts |
| 📜 Logs | Audit log of sensitive admin actions |
| ⚙️ Settings | Maintenance mode, required channels, languages, rate limits |

---

## MongoDB Collections

`users, admins, channels, contents, movies, series, episodes, files, verifications, subscriptions, required_channels, shortener_links, requests, search_history, broadcasts, broadcast_jobs, admin_logs, analytics, settings`

All required indexes (unique `telegram_id`, compound episode index, etc.) are created automatically on startup.

---

## Troubleshooting

**`ConnectionError: Error -2 connecting to redis:6379. Name or service not known`**

The bot cannot resolve the Redis hostname. Fixes:

1. **`docker-compose` + `REDIS_URL=redis://localhost` in `.env`:** the `environment` block of `docker-compose.yml` automatically overrides `REDIS_URL` to `redis://redis:6379/0` (and `MONGODB_URI` to `mongodb://mongo:27017`) — leave those values in `.env` as they are when using Docker Compose.
2. **Bot container deployed without the Redis service** (e.g., a PaaS running only the bot image): set `REDIS_URL` to a reachable Redis instance (e.g., Upstash Redis) in `.env`.
3. **`TelegramConflictError: terminated by other getUpdates request`:** another instance of the same bot is running elsewhere. Only one polling instance can run per bot token.

**Graceful Redis fallback (built in)**

If Redis is unreachable, the bot automatically falls back to an **in-memory store** and keeps working. Rate limits are then disabled and caches/tokens are lost on restart, so connect Redis properly as soon as possible. A warning is logged at startup when fallback mode activates.

## Security

- Secrets via `.env` only — never in code
- Secure verification tokens (256-bit random), single-use, TTL-bounded
- HMAC-signed verification callbacks
- Role-based admin permissions with audit logging
- Rate limiting on search, callbacks, verification, requests
- Input normalization; errors never expose stack traces or credentials

---

## Project Structure

```
movie_search_bot/
├── app/
│   ├── bot.py            # entry point (polling/webhook)
│   ├── config.py         # all config + UI image file_ids
│   ├── handlers/         # start, commands, inline, movie, series, episode, verification, subscription, request, admin
│   ├── keyboards/        # main, movie, series, verification, admin
│   ├── services/         # search, redis, verification, shortener, content, indexer, broadcast, analytics
│   ├── database/
│   │   ├── mongodb.py    # connection + indexes
│   │   └── repositories/ # users, content, access, misc
│   ├── middleware/       # auth, ban, rate_limit
│   └── utils/            # parser, tokens, logging
├── web/
│   ├── main.py           # FastAPI app (webhook + verification)
│   └── routes/verification.py
├── tests/
├── scripts/backup.sh
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```
