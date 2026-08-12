# Telegram Movie & Series Search Bot — VPS Deployment Guide

This guide walks you through deploying the bot on any VPS (Ubuntu 22.04 / 24.04) using Docker. The whole process takes about 15 minutes.

## 1. Prepare the VPS

Connect to your VPS via SSH and install the dependencies:

```bash
# Update packages
sudo apt update && sudo apt upgrade -y

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh && sudo sh get-docker.sh

# Install Docker Compose plugin
sudo apt install -y docker-compose-plugin

# Run Docker without sudo
sudo usermod -aG docker $USER
# Log out and back in after this command
```

## 2. Clone the Repository

```bash
git clone https://github.com/rajgu764-ui/Content-Search.git
cd Content-Search
```

> Important: the bot repository does **not** contain a `.env` file (it is git-ignored for security). You create it in the next step.

## 3. Create the `.env` File

Copy the example template and fill in your values:

```bash
cp .env.example .env
nano .env
```

Required values (replace the placeholders with your own):

| Variable | Meaning | Example |
|---|---|---|
| `BOT_TOKEN` | Bot token from BotFather | `8782149585:AAFjJpwq...` |
| `BOT_NAME` | Bot username without the @ | `fun_hub1_bot` |
| `OWNER_ID` | Your Telegram user ID | `8747490676` |
| `ADMIN_IDS` | Comma-separated admin IDs | `8747490676` |
| `MONGODB_URL` | MongoDB Atlas connection string | `mongodb+srv://...` |
| `BIN_CHANNEL` | Channel for storing files (with bot as admin) | `-1004376062580` |
| `DATABASE_CHANNEL` | Channel for database/file links | `-1004376062580` |
| `LOG_CHANNEL` | Activity log channel | `-1003949564466` |
| `PREMIUM_LOG_CHANNEL` | Premium subscription log | `-1003701301311` |
| `VERIFIED_LOG_CHANNEL` | Verified-user log | `-1003966392215` |
| `AUTH_CHANNEL` | Forced-subscription channel | `-1003790425512` |
| `SUPPORT_GROUP` | Support group ID | `-1003941765762` |
| `REDIS_URL` | Redis URL (optional) | `redis://localhost:6379/0` |

All other settings (verification keys, image URLs, timeouts) already have working defaults in `.env.example` and can be left as-is.

## 4. Build and Start

```bash
# Build the image and start both the bot and the verification web server
sudo docker compose up -d --build

# Watch the logs
sudo docker compose logs -f
```

Two services will start:

- `bot` — the Telegram bot itself (polling mode by default).
- `web` — the FastAPI verification server on port 8000.

## 5. Expose the Verification Server (Required for User Verification)

The verification feature needs a public HTTPS URL. Options:

1. **Cloudflare Tunnel (recommended, free):**
   ```bash
   cloudflared tunnel --url http://localhost:8000
   ```
2. Or place **Caddy / Nginx** in front of port 8000 with an SSL certificate.

Then set in `.env`:

```
WEBHOOK_BASE_URL=https://your-verification-domain.com
WEB_SERVER_PORT=8000
```

If you do not use verification at all, you can set `VERIFICATION_ENABLED=false` in `.env`.

## 6. Useful Commands

```bash
sudo docker compose restart        # restart after editing .env
sudo docker compose logs -f bot    # watch bot logs
sudo docker compose ps             # check services are up
sudo docker compose down           # stop everything
sudo ./scripts/backup.sh           # database backup script
```

## 7. Channel Setup Checklist

Make sure the bot is an **admin** in all of these channels/groups:

- Bin / Database channel (`BIN_CHANNEL`)
- Log channel (`LOG_CHANNEL`)
- Premium log channel (`PREMIUM_LOG_CHANNEL`)
- Verified log channel (`VERIFIED_LOG_CHANNEL`)
- Auth channel (`AUTH_CHANNEL`, if forced subscription is enabled)

## 8. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `TelegramConflictError` in logs | Another bot instance polling the same token | Stop the old instance (other VPS, local run, or hosting panel) |
| `Forbidden: bot is not a member` | Bot not admin in a channel | Add bot as admin with post permissions |
| Verification links don't open | No public HTTPS URL | Set up Cloudflare tunnel or reverse proxy (step 5) |
| Bot starts then dies | Missing `.env` or bad MongoDB URL | Check `docker compose logs bot` |

## 9. Updating the Bot Later

```bash
cd ~/Content-Search
git pull origin master
sudo docker compose up -d --build
```
