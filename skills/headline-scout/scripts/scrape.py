#!/usr/bin/env python3
"""
headline-scout — Reaksiyoner daily headline crawler.

Strategy:
  1. For every configured source, try RSS feeds first (fast, paywall-friendly).
  2. Fall back to Lightpanda CDP (lightpanda serve --port 9222) only when RSS
     is missing, returns truncated summaries, or the user passed --lightpanda.
  3. Score, dedupe, rank.
  4. Write today.json + print a short markdown summary to stdout.

Dependencies (install once on the VPS):
    pip install feedparser pyyaml python-dateutil playwright requests
    playwright install chromium   # only needed if you want a Lightpanda alt

Lightpanda binary:
    Linux/VPS:  curl -L -o lightpanda https://github.com/lightpanda-io/browser/releases/latest/download/lightpanda-x86_64-linux
                chmod +x lightpanda && sudo mv lightpanda /usr/local/bin/
    macOS:      brew install lightpanda-io/tap/lightpanda
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass, asdict, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import feedparser
import yaml
from dateutil import parser as dateparser

ROOT = Path(__file__).resolve().parent.parent  # skill folder
SOURCES_FILE = ROOT / "sources.yml"

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Headline:
    id: str
    source: str
    source_label: str
    lang: str
    url: str
    title: str
    summary: str
    published: str           # ISO 8601
    byline: Optional[str] = None
    guessed_category: Optional[str] = None
    guessed_fmt: Optional[str] = None
    score: float = 0.0
    score_reasons: list[str] = field(default_factory=list)
    needs_lightpanda: bool = False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def slugify(s: str, max_len: int = 60) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s[:max_len] or "untitled"


def parse_when(value) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not value:
        return datetime.now(timezone.utc)
    try:
        dt = dateparser.parse(value)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)


def within_window(published: datetime, since: timedelta) -> bool:
    return (datetime.now(timezone.utc) - published) <= since


def parse_since(s: str) -> timedelta:
    m = re.fullmatch(r"(\d+)\s*([hdw])", s.strip().lower())
    if not m:
        raise ValueError(f"--since must look like 24h / 3d / 1w, got {s!r}")
    n, unit = int(m.group(1)), m.group(2)
    return {"h": timedelta(hours=n), "d": timedelta(days=n), "w": timedelta(weeks=n)}[unit]


def strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

ARGUMENT_MARKERS = (
    "but ", "however", "argues", "claim", "evidence", "data shows", "warning",
    "why ", "how ", "behind", "the case for", "the case against",
    "поэтому", "однако", "почему", "как ", "анализ",
    "pourquoi", "comment", "analyse", "enquête", "tribune",
)
LONGFORM_MARKERS = (
    "long read", "the long read", "analysis", "investigation", "essay",
    "opinion", "feature", "explainer", "deep dive",
    "анализ", "репортаж", "колонка",
    "tribune", "analyse", "enquête", "reportage", "récit",
)

CATEGORY_HINTS = {
    "dünya": ("world", "geopolit", "diplomat", "war", "ukraine", "china", "russia",
              "israel", "gaza", "europe", "africa", "pacific", "asia"),
    "siyaset": ("politic", "election", "parliament", "president", "minister",
                "policy", "правительств", "избира", "élection", "gouvernement"),
    "tarih": ("history", "archive", "century", "war ii", "1917", "1923",
              "history of", "история"),
    "ekonomi": ("econom", "inflation", "central bank", "fed", "ecb", "trade",
                "tariff", "market", "industrial", "supply chain", "энерг"),
    "teknoloji": ("ai", "artificial intelligence", "open source", "model",
                  "semiconductor", "chip", "interpretabil", "rationality",
                  "alignment", "agent", "llm", "технолог"),
    "bilim": ("science", "research", "study", "climate", "quantum", "physic",
              "biolog", "neuro"),
    "kültür": ("culture", "art", "film", "novel", "literature", "museum",
               "exhibition", "biennale", "music"),
    "savaş": ("war", "military", "defen", "missile", "drone", "nato", "force"),
}

FMT_HINTS = {
    "belgesel": ("investigation", "leaked", "documents", "exclusive", "inside",
                 "тайн", "enquête"),
    "yorum": ("opinion", "comment", "view", "argue", "the case", "колонка",
              "tribune", "analyse"),
    "veri": ("data", "chart", "in numbers", "statistics", "график", "tableau"),
    "saha": ("on the ground", "reporting from", "dispatch", "репортаж",
             "reportage"),
    "sutun": ("column", "diary", "notebook", "колонка", "chronique"),
    "uzun": ("the long read", "long read", "feature", "essay", "récit"),
    "soylesi": ("interview", "in conversation", "q&a", "интервью", "entretien"),
}


def guess_category(text: str) -> Optional[str]:
    lc = text.lower()
    scored = {cat: sum(1 for kw in kws if kw in lc) for cat, kws in CATEGORY_HINTS.items()}
    best = max(scored.items(), key=lambda kv: kv[1])
    return best[0] if best[1] > 0 else None


def guess_fmt(text: str) -> Optional[str]:
    lc = text.lower()
    scored = {f: sum(1 for kw in kws if kw in lc) for f, kws in FMT_HINTS.items()}
    best = max(scored.items(), key=lambda kv: kv[1])
    return best[0] if best[1] > 0 else None


def score_headline(h: Headline, weights: dict, source_trust: dict) -> Headline:
    title_summary = f"{h.title} {h.summary}".lower()
    reasons = []

    argument = sum(1 for m in ARGUMENT_MARKERS if m in title_summary)
    argument_norm = min(argument / 3.0, 1.0)
    if argument_norm > 0.3:
        reasons.append("argument-dense")

    longform = sum(1 for m in LONGFORM_MARKERS if m in title_summary)
    longform_norm = min(longform / 2.0, 1.0)
    if longform_norm > 0.0:
        reasons.append("longform-shaped")

    cat = h.guessed_category or guess_category(title_summary)
    h.guessed_category = cat
    category_norm = 1.0 if cat else 0.2
    if cat:
        reasons.append(f"kategori:{cat}")

    fmt = h.guessed_fmt or guess_fmt(title_summary)
    h.guessed_fmt = fmt
    if fmt:
        reasons.append(f"fmt:{fmt}")

    age_h = (datetime.now(timezone.utc) - parse_when(h.published)).total_seconds() / 3600
    recency_norm = max(0.0, 1.0 - age_h / 72.0)
    if age_h < 24:
        reasons.append("fresh")

    trust_norm = source_trust.get(h.source, 0.5)

    score = 10 * (
        weights["argument_density"] * argument_norm
        + weights["format_fit"] * longform_norm
        + weights["category_fit"] * category_norm
        + weights["recency"] * recency_norm
        + weights["source_trust"] * trust_norm
    )
    h.score = round(score, 2)
    h.score_reasons = reasons
    return h


# ---------------------------------------------------------------------------
# RSS fetch
# ---------------------------------------------------------------------------

def fetch_rss(source_cfg: dict, since: timedelta) -> tuple[list[Headline], list[str]]:
    items: list[Headline] = []
    errors: list[str] = []
    key = source_cfg["key"]
    label = source_cfg["label"]
    lang = source_cfg["lang"]
    with_body = source_cfg.get("with_body", False)

    for feed_url in source_cfg.get("rss", []):
        try:
            parsed = feedparser.parse(feed_url)
            if parsed.bozo and not parsed.entries:
                errors.append(f"{key} rss bozo: {feed_url} ({parsed.bozo_exception})")
                continue
            for entry in parsed.entries:
                title = strip_html(entry.get("title", "")).strip()
                if not title:
                    continue
                url = entry.get("link", "").strip()
                if not url:
                    continue
                published = parse_when(
                    entry.get("published") or entry.get("updated") or entry.get("pubDate")
                )
                if not within_window(published, since):
                    continue
                summary_raw = entry.get("summary") or entry.get("description") or ""
                if with_body and entry.get("content"):
                    summary_raw = entry["content"][0].get("value", summary_raw)
                summary = strip_html(summary_raw)[:1200]
                byline = None
                if entry.get("author"):
                    byline = strip_html(entry["author"]).strip()
                h = Headline(
                    id=f"{key}-{slugify(title)}",
                    source=key,
                    source_label=label,
                    lang=lang,
                    url=url,
                    title=title,
                    summary=summary,
                    published=published.isoformat(),
                    byline=byline,
                    needs_lightpanda=(len(summary) < 80
                                      and any(kw in summary.lower()
                                              for kw in ("subscribe", "read more", "paywall", "abonné"))),
                )
                items.append(h)
        except Exception as e:
            errors.append(f"{key} rss error: {feed_url}: {e}")
    return items, errors


# ---------------------------------------------------------------------------
# Lightpanda fetch (CDP via Playwright sync API)
# ---------------------------------------------------------------------------

class LightpandaSession:
    """Spawn `lightpanda serve --port N`, hand back a CDP endpoint."""

    def __init__(self, port: int = 9222):
        self.port = port
        self.proc: subprocess.Popen | None = None

    def __enter__(self):
        if not self._port_free():
            raise RuntimeError(f"Port {self.port} is already in use — pass --lightpanda-port")
        self.proc = subprocess.Popen(
            ["lightpanda", "serve", "--host", "127.0.0.1", "--port", str(self.port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            preexec_fn=os.setsid if os.name != "nt" else None,
        )
        # wait for port to open (up to 5s)
        for _ in range(50):
            if not self._port_free():
                break
            time.sleep(0.1)
        else:
            self._kill()
            raise RuntimeError("lightpanda failed to bind port — is the binary installed?")
        return f"http://127.0.0.1:{self.port}"

    def __exit__(self, exc_type, exc, tb):
        self._kill()

    def _port_free(self) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            return s.connect_ex(("127.0.0.1", self.port)) != 0

    def _kill(self):
        if self.proc and self.proc.poll() is None:
            try:
                if os.name == "nt":
                    self.proc.terminate()
                else:
                    os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
                self.proc.wait(timeout=3)
            except Exception:
                self.proc.kill()


def fetch_lightpanda(source_cfg: dict, since: timedelta) -> tuple[list[Headline], list[str]]:
    lp = source_cfg.get("lightpanda", {})
    if not lp.get("enabled"):
        return [], []
    url = lp.get("url")
    selector = lp.get("selector")
    if not url or not selector:
        return [], [f"{source_cfg['key']} lightpanda: url/selector missing"]
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [], [f"{source_cfg['key']} lightpanda: playwright not installed"]

    items: list[Headline] = []
    errors: list[str] = []
    key = source_cfg["key"]
    try:
        with LightpandaSession() as cdp_url:
            with sync_playwright() as pw:
                browser = pw.chromium.connect_over_cdp(cdp_url)
                ctx = browser.new_context()
                page = ctx.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=15_000)
                anchors = page.query_selector_all(selector)
                for a in anchors[:30]:
                    title = (a.inner_text() or "").strip()
                    href = a.get_attribute("href") or ""
                    if not title or not href:
                        continue
                    if href.startswith("/"):
                        from urllib.parse import urljoin
                        href = urljoin(url, href)
                    items.append(Headline(
                        id=f"{key}-{slugify(title)}",
                        source=key,
                        source_label=source_cfg["label"],
                        lang=source_cfg["lang"],
                        url=href,
                        title=title,
                        summary="",  # Lightpanda mode = headlines only
                        published=datetime.now(timezone.utc).isoformat(),
                        byline=None,
                        needs_lightpanda=True,
                    ))
                browser.close()
    except Exception as e:
        errors.append(f"{key} lightpanda: {e}")
    return items, errors


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Reaksiyoner headline scout")
    ap.add_argument("--top", type=int, default=None, help="how many to keep")
    ap.add_argument("--since", default=None, help="freshness window, e.g. 24h, 3d")
    ap.add_argument("--lightpanda", action="store_true",
                    help="force Lightpanda fallback for paywalled sources")
    ap.add_argument("--out", default="today.json", help="manifest output path")
    ap.add_argument("--sources", default=str(SOURCES_FILE),
                    help="path to sources.yml")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.sources).read_text(encoding="utf-8"))
    since = parse_since(args.since or cfg.get("since_default", "24h"))
    top = args.top or cfg.get("top_default", 12)
    weights = cfg.get("scoring", {})
    weights = {
        "argument_density": weights.get("argument_density", 0.3),
        "format_fit": weights.get("format_fit", 0.25),
        "category_fit": weights.get("category_fit", 0.2),
        "recency": weights.get("recency", 0.15),
        "source_trust": weights.get("source_trust", 0.1),
    }
    source_trust = {
        "ft": 0.85, "economist": 0.85, "lemonde": 0.8,
        "guardian": 0.7, "kommersant": 0.65, "lesswrong": 0.6,
    }

    all_items: list[Headline] = []
    failed: list[str] = []
    attempted: list[str] = []

    for src in cfg["sources"]:
        attempted.append(src["key"])
        rss_items, rss_errors = fetch_rss(src, since)
        failed.extend(rss_errors)
        if rss_items:
            all_items.extend(rss_items)
        if args.lightpanda or not rss_items:
            lp_items, lp_errors = fetch_lightpanda(src, since)
            failed.extend(lp_errors)
            # Only add lightpanda items that don't duplicate RSS items by URL
            seen_urls = {h.url for h in rss_items}
            all_items.extend(h for h in lp_items if h.url not in seen_urls)

    # Dedupe by normalized title (first 60 chars).
    seen_titles: set[str] = set()
    deduped: list[Headline] = []
    for h in all_items:
        key = re.sub(r"\W+", "", h.title.lower())[:60]
        if key in seen_titles:
            continue
        seen_titles.add(key)
        deduped.append(h)

    # Score.
    for h in deduped:
        score_headline(h, weights, source_trust)

    deduped.sort(key=lambda h: h.score, reverse=True)
    top_items = deduped[:top]

    manifest = {
        "scanned_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "sources_attempted": attempted,
        "sources_failed": [s for s in attempted
                           if not any(h.source == s for h in deduped)],
        "since": str(since),
        "total_seen": len(deduped),
        "items": [asdict(h) for h in top_items],
        "warnings": failed,
    }

    out_path = Path(args.out)
    out_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Markdown summary on stdout.
    now = datetime.now().strftime("%d %B %Y, %H:%M")
    print(f"# Bugünün taraması — {now}")
    print()
    print(f"**{len(attempted)} kaynak tarandı · {len(deduped)} başlık görüldü · "
          f"{len(top_items)}'i öne çıkarıldı**")
    if manifest["sources_failed"]:
        print(f"\n_Boş dönen kaynaklar: {', '.join(manifest['sources_failed'])}_")
    print("\n## En güçlü 5\n")
    for i, h in enumerate(top_items[:5], 1):
        cat = h.guessed_category or "?"
        fmt = h.guessed_fmt or "?"
        print(f"{i}. **[{h.source_label}]** *{h.title}* — {h.score} · {cat} / {fmt}")
        if h.summary:
            print(f"   {h.summary[:200]}{'…' if len(h.summary) > 200 else ''}")
        print(f"   {h.url}\n")
    print(f"(devamı `{out_path}` içinde — toplam {len(top_items)} başlık)")
    print()
    print("Hangilerini çeviriye gönderelim? id'leri ya da numaraları yaz — "
          "sonra `realist-translator` skill'ine devrediyorum.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
