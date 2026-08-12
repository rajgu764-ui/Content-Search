# Railway Deployment Guide — Telegram Movie & Series Bot

Railway does **not** run `docker-compose.yml` as a whole. Each service in the compose file
becomes a **separate Railway service**, and databases should use Railway's managed
templates (MongoDB / Redis) instead of raw Docker images. This guide shows the exact setup.

## Overview of the target setup

| Railway service | Purpose | How to create |
|---|---|---|
| `movie-search-bot` | Your bot + FastAPI verification server | GitHub repo (Dockerfile) |
| `mongodb` | Database (managed) | MongoDB template |
| `redis` | Cache / rate-limit (managed) | Redis template |

Total cost is usually **$0** on the free/hobby tier for a small bot (usage-based billing
applies after Railway's free trial credits run out).

## Step 1 — Create the databases

1. Open your Railway project (https://railway.com/dashboard → New Project).
2. Click **Deploy → Redis** → deploy the official Redis template.
3. Click **Deploy → MongoDB** (if available) — otherwise use the **MongoDB Atlas** cluster
   you already have. Your current connection string works fine:
   ```
   mongodb+srv://infinity-linker:infinity-linker-5853@cluster0.w3uex4d.mongodb.net/?appName=Cluster0
   ```

4. Click the **Redis** service → **Variables** tab. Copy the `REDIS_URL` value (it looks like
   `redis://default:password@host:port`).

## Step 2 — Deploy the bot from GitHub

1. Railway dashboard → **Deploy → Deploy from GitHub repo** → select `rajgu764-ui/Content-Search`.
2. Railway will auto-detect the **Dockerfile** and build the service.
3. While building, click the service → **Variables** and add these (exact names):

   ```
   BOT_TOKEN=8782149585:AAFjJpwqzwCyTuWey8IJkvYWXunqzbHh7zI
   BOT_NAME=fun_hub1_bot
   BOT_MODE=polling
   OWNER_ID=8747490676
   ADMIN_IDS=8747490676

   DATABASE_CHANNEL=-1004376062580
   LOG_CHANNEL=-1003949564466
   PREMIUM_LOG_CHANNEL=-1003701301311
   VERIFIED_LOG_CHANNEL=-1003966392215
   SUPPORT_GROUP=-1003941765762
   AUTH_CHANNEL=-1003790425512

   MONGODB_URI=mongodb+srv://infinity-linker:infinity-linker-5853@cluster0.w3uex4d.mongodb.net/?appName=Cluster0
   MONGODB_DATABASE=movie_search_bot
   REDIS_URL=<paste the REDIS_URL from Step 1>

   API_ID=38238843
   API_HASH=5b7058ea5276e86c0c306af709846b03

   TMDB_ENABLED=true
   TMDB_KEYS=fb7bb23f03b6994dafc674c074d01761,e55425032d3d0f371fc776f302e7c09b,8301a21598f8b45668d5711a814f01f6

   WEB_SERVER_PORT=8000
   ```

   (Leave `WEBHOOK_URL`, `WEBHOOK_BASE_URL`, `SHORTENER_API_URL` **empty** for now —
   the bot handles the missing webhook gracefully.)

## Step 3 — Expose the verification port (optional)

The FastAPI verification server listens on port 8000 (declared `EXPOSE 8000` in the
Dockerfile). Railway automatically generates a public URL for HTTP ports:

1. Service → **Settings → Networking → Generate Domain**.
2. Railway assigns `https://<project>.up.railway.app`.
3. Set in Variables: `WEBHOOK_BASE_URL=https://<project>.up.railway.app`.
4. Redeploy (Railway auto-redeploys when you save variables).

This URL is what the verification links in the bot will point to.

## Step 4 — Telegram polling mode (no webhook needed)

Because `BOT_MODE=polling`, you do **not** need to configure a Telegram webhook.
The bot connects outbound from Railway to Telegram automatically. Nothing else required.

## Step 5 — Verify and maintain

- Railway → service → **Logs** tab: you should see `Bot started as @fun_hub1_bot`.
- **Auto-deploy on push**: Railway watches your GitHub repo, so `git push` to `master`
  auto-redeploys the latest code.
- **Persistent volumes**: do **not** run the `backup` or MongoDB/Redis containers locally
  on Railway — use the managed templates (Step 1), so data survives restarts.
- **Sleep / idle**: Railway's free plan may sleep idle services. For a Telegram bot this
  is usually fine (polling wakes it), but if you want it always-on, enable the
  "Always On" option in service settings or keep the web domain attached.

## Updating your bot later

Any time you push to GitHub (`git push origin master`), Railway rebuilds and redeploys
automatically. To add new env vars later, edit the **Variables** tab and click
**Redeploy**.

## Common problems

| Symptom | Fix |
|---|---|
| "Redis unreachable" warning in logs | Variables → `REDIS_URL` not set or wrong; paste from the Redis service variables |
| Bot not responding | Check Logs tab; make sure `BOT_MODE=polling` and `BOT_TOKEN` correct |
| Verify button URL dead | Set `WEBHOOK_BASE_URL` to the Railway domain (Step 3) |
| Deployment fails to build | Railway reads the Dockerfile; ensure Dockerfile is at repo root (it is) |
