"""
Metadata parser for content indexer.

Parses authorized content channel message captions/filenames into structured
movie / series / episode metadata. The parser is intentionally conservative:
content that cannot be parsed is stored as-is for manual review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

QUALITY_PATTERN = re.compile(r"\b(480p|720p|1080p|2160p|4K)\b", re.IGNORECASE)
YEAR_PATTERN = re.compile(r"\b(19[5-9]\d|20[0-2]\d)\b")
EPISODE_PATTERN = re.compile(
    r"[.\s_-]+(?:S(\d{1,2})[.\s_-]*E(\d{1,3})|Season\.?(\d{1,2})[.\s_-]*(?:Episode|Ep\.?)[\s_-]*(\d{1,3}))",
    re.IGNORECASE,
)
SEASON_ONLY_PATTERN = re.compile(
    r"\bSeason\.?\s*(\d{1,2})\b|\bS(\d{1,2})\b(?!E\d)", re.IGNORECASE
)
LANGUAGE_MAP: dict[str, str] = {
    "english": "English",
    "eng": "English",
    "hindi": "Hindi",
    "hin": "Hindi",
    "bangla": "Bangla",
    "bengali": "Bangla",
    "tamil": "Tamil",
    "tam": "Tamil",
    "telugu": "Telugu",
    "tel": "Telugu",
    "malayalam": "Malayalam",
    "mal": "Malayalam",
    "kannada": "Kannada",
    "kan": "Kannada",
    "dual": "Dual",
    "dubl": "Dubbed",
    "dubbed": "Dubbed",
    "org": "Original",
    "original": "Original",
}
LANGUAGE_PATTERN = re.compile(r"\b(" + "|".join(sorted(LANGUAGE_MAP, key=len, reverse=True)) + r")\b", re.IGNORECASE)


@dataclass
class ParsedContent:
    title: str = ""
    normalized_title: str = ""
    content_type: str = "unknown"  # movie | series | episode | unknown
    year: int | None = None
    season: int | None = None
    episode: int | None = None
    languages: list[str] = field(default_factory=list)
    qualities: list[str] = field(default_factory=list)
    raw: str = ""


FORMAT_TOKENS = ("bluray", "blu-ray", "webdl", "web-dl", "webrip", "hdrip", "brrip",
                 "hdtv", "dvdrip", "dvdscr", "proper", "repack", "extended", "uncut")


def normalize_title(title: str) -> str:
    """Normalize title for search: lowercase, collapse whitespace."""
    text = title.lower()
    # Remove season/episode markers and brackets early
    text = re.sub(r"s\d{1,2}e\d{1,3}", " ", text)
    text = re.sub(r"season\.?\s*\d+", " ", text)
    text = re.sub(r"episode\.?\s*\d+", " ", text)
    text = re.sub(r"[.\-_]+", " ", text)
    text = re.sub(r"[\[\](){}@#$&*|<>:;]", " ", text)
    # Strip standalone noise tokens only (word-boundary safe)
    noise = (r"\b(480p|720p|1080p|2160p|4k|hd|full|bluray|webdl|web\s?dl|webrip|"
             r"hdcam|camrip|x264|x265|hevc|aac|mp4|mkv|avi|dual|audio|eng|hin)\b")
    text = re.sub(noise, " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def detect_language(text: str) -> list[str]:
    matches = LANGUAGE_PATTERN.findall(text)
    seen, languages = set(), []
    for match in matches:
        normalized = LANGUAGE_MAP.get(match.lower(), "")
        if normalized and normalized not in seen:
            seen.add(normalized)
            languages.append(normalized)
    return languages


def parse_content(text: str) -> ParsedContent:
    """Parse a caption or filename into structured content metadata."""
    parsed = ParsedContent(raw=text.strip())

    if not text.strip():
        return parsed

    # Quality
    qualities = QUALITY_PATTERN.findall(text.upper())
    parsed.qualities = sorted(set(q.lower() for q in qualities), key=lambda q: int(q[:-1]))

    # Language
    parsed.languages = detect_language(text)

    # Year
    year_matches = YEAR_PATTERN.findall(text)
    if year_matches:
        parsed.year = int(year_matches[0])

    # Episode / season
    ep_match = EPISODE_PATTERN.search(text)
    season_match = SEASON_ONLY_PATTERN.search(text)

    if ep_match:
        season = ep_match.group(1) or ep_match.group(3)
        episode = ep_match.group(2) or ep_match.group(4)
        if season:
            parsed.season = int(season)
        if episode:
            parsed.episode = int(episode)
            parsed.content_type = "episode"
        elif season:
            parsed.season = int(season)
            parsed.content_type = "series"
    elif season_match:
        parsed.season = int(season_match.group(1) or season_match.group(2))
        parsed.content_type = "series"
    elif parsed.year or parsed.qualities:
        # Year or quality markers present without season info -> movie
        parsed.content_type = "movie"
    # Title: the leading segment before year/quality markers
    title = text
    title = title.lower()
    title = re.sub(r"[^a-z0-9\s]", "", title)
    for token in FORMAT_TOKENS:
        title = title.replace(token, " ")  # remove year occurrence
    title = re.sub(r"\b(480p|720p|1080p|2160p|4k)\b", "", title, flags=re.IGNORECASE)
    # Remove any 4-digit year so "Avengers Endgame 2019" matches TMDB "Avengers Endgame"
    title = re.sub(r"\b(19\d{2}|20\d{2})\b", " ", title)
    # Remove detected language words — they must not remain part of the title
    for word in re.findall(r"\b[a-z]+\b", title):
        if word in LANGUAGE_MAP:
            title = title.replace(word, " ")
    title = re.sub(r"[._\-]+", " ", title)
    title = re.sub(r"\s+", " ", title).strip()
    parsed.title = title
    parsed.normalized_title = normalize_title(title)

    return parsed
