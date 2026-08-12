# Content Upload Guide — Telegram Movie & Series Bot

This document explains the complete content upload workflow for the bot deployed at
[github.com/rajgu764-ui/Content-Search](https://github.com/rajgu764-ui/Content-Search).

## Overview

The bot stores files in your **database channel** (`DATABASE_CHANNEL`, e.g. `-1004376062580`)
and keeps only **metadata + Telegram message references** in MongoDB. This means the actual
video files always live in the Telegram channel (no external hosting), and the bot simply
forwards the channel message to users after verifying them.

The flow is:

> Upload file to channel (with a specific caption format) → Admin panel → "Indexer" →
> Bot reads the caption → Saves metadata to MongoDB + links the channel message ID →
> Users search TMDB → See "✅ Available" → Tap and receive the forwarded file.

## Step 1 — Prepare the database channel

The bot must be an **admin** of the database channel with permissions to post messages and
read channel history. The channel ID is set in `.env`:

```
DATABASE_CHANNEL=-1004376062580
```

## Step 2 — Upload the video file to the channel

Forward (or upload) the movie / series episode file to the database channel with a
**caption** following the recognized naming pattern. The indexer parses the caption to
extract title, year, quality, language, season, and episode.

### Caption patterns

| Type | Caption example | What the bot extracts |
|---|---|---|
| Movie | `Avengers Endgame 2019 1080p Bangla` | title: Avengers Endgame, year: 2019, quality: 1080p, language: Bangla |
| Movie (multi-quality) | `Inception 2010 480p 720p 1080p` | title: Inception, year: 2010, qualities: 480p/720p/1080p |
| Episode | `Stranger Things S01E05 720p Hindi` | series: Stranger Things, season: 1, episode: 5, quality: 720p |
| Season-only | `Money Heist Season 2` | series: Money Heist, season: 2 |

Rules:

- Qualities must be written as `480p`, `720p`, `1080p`, or `2160p` (also `4K`).
- The year must be a 4-digit number (`2019`, `2010`, ...).
- Episode notation accepts `S01E05`, `S1E5`, `Season 1 Episode 5`, or `1x05`.
- Languages (`English`, `Hindi`, `Bangla`, `Tamil`, `Telugu`, `Malayalam`, `Kannada`)
  are auto-detected from the caption.
- You may upload the **same title multiple times with different qualities** — each upload
  creates a separate quality entry the user can choose from.

## Step 3 — Index the uploaded content

Once files are in the channel, tell the bot to index them. This step links each channel
message to its metadata so users can receive the file.

### Option A — Indexer panel (recommended)

1. Open the bot and tap **/admin**.
2. Tap **Content → Indexer**.
3. Tap **Full Re-Index** to index the whole channel (starts from message ID 1),
   or **Index Range** to index specific message IDs (e.g. `100 101 102`).
4. The panel shows live stats: processed, new, skipped, errors.

### Option B — Environment variables

Set these in `.env` and restart to index a specific channel range automatically:

```
INDEXER_CHANNEL_ID=-1004376062580
INDEXER_BATCH_SIZE=50
INDEXER_START_MESSAGE_ID=1
```

## Step 4 — Verify it works

1. In the bot, type a title, e.g. `Avengers`.
2. TMDB results appear. Titles with files in the channel show **"✅ Available in database"**.
3. Tap the title → choose language → choose quality → the bot forwards the channel file
   (after verification / channel-join checks).
4. If a file is missing, the user sees **"❌ File Not Found"** instead of a broken message.

## Troubleshooting

| Problem | Cause / Fix |
|---|---|
| Content stays "Not in database yet" after indexing | Caption didn't match the pattern; re-upload with a cleaner caption and re-index |
| Indexer shows many skipped | Captions are unparseable (check the recognized patterns above) |
| "File not found" error on delivery | The message was deleted from the database channel; re-upload and re-index |
| Indexer errors out immediately | Bot is not admin of the channel, or channel ID is wrong in `.env` |
| Duplicate entries | Same caption uploaded twice creates one entry per upload; use `/admin → Content` to remove duplicates |

## Notes

- Indexing never moves or deletes your files — it only records the channel message ID.
- You can safely delete a bad entry from the bot's `/admin → Content` panel without
  touching the channel.
- New uploads after the full index can be added with **Index Range** (just pass the new
  message IDs) — no need to re-index the whole channel.
