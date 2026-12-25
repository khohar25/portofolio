"""Automatically generate a bilingual article via Gemini API (Vertex AI Express or AI Studio)
with strict model floor (Carbon/Neon/Helium/Hydrogen, never Flash), mandatory Google Search
grounding, live HTTP source verification, and a 2nd-stage fact-check audit pass for nonfiction.

Zero third-party dependencies (Python 3.12 stdlib only).
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import html
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
WIB = timezone(timedelta(hours=7))

ALLOWED_MODELS = (
    'gemini-4-carbon',
    'gemini-4-neon',
    'gemini-4-helium',
    'gemini-helium',
    'gemini-4-hydrogen',
)
DEFAULT_MODEL = 'gemini-4-neon'
DEFAULT_MIN_SOURCES = 2
DEFAULT_API_URL = 'https://khoharrohman.my.id/api/publish'

MODEL_FALLBACK_CHAINS = {
    'gemini-4-carbon': ['gemini-4-carbon', 'gemini-4-neon', 'gemini-4-helium', 'gemini-helium', 'gemini-4-hydrogen'],
    'gemini-4-neon': ['gemini-4-neon', 'gemini-4-helium', 'gemini-helium', 'gemini-4-hydrogen'],
    'gemini-4-helium': ['gemini-4-helium', 'gemini-helium', 'gemini-4-hydrogen'],
    'gemini-helium': ['gemini-helium', 'gemini-4-helium', 'gemini-4-hydrogen'],
    'gemini-4-hydrogen': ['gemini-4-hydrogen'],
}

HTN_RSS_FEEDS = (
    'https://www.antaranews.com/rss/hukum.xml',
    'https://www.antaranews.com/rss/politik.xml',
    'https://feeds.bbci.co.uk/indonesia/rss.xml',
    'https://www.cnnindonesia.com/nasional/rss',
)

JAWA_RSS_FEEDS = (
    'https://www.antaranews.com/rss/hiburan.xml',
    'https://feeds.bbci.co.uk/indonesia/rss.xml',
    'https://www.cnnindonesia.com/nasional/rss',
)

HTN_KEYWORDS = (
    'hukum',
    'konstitusi',
    'mahkamah',
    'dpr',
    'undang-undang',
    'uu ',
    'pemilu',
    'pilkada',
    'kpk',
    'kuhp',
    'presiden',
    'menteri',
    'negara',
    'otonomi',
    'hakim',
    'kejaksaan',
    'kpu',
    'bawaslu',
    'peraturan',
    'putusan',
    'uji materi',
    'parlemen',
    'legislasi',
    'pemerintah',
)

JAWA_KEYWORDS = (
    'jawa',
    'keraton',
    'wayang',
    'batik',
    'keris',
    'gamelan',
    'sejarah',
    'budaya',
    'tradisi',
    'adat',
    'candi',
    'sunda',
    'majapahit',
    'mataram',
    'santet',
    'primbon',
    'mistis',
    'borobudur',
    'prambanan',
    'jogja',
    'yogyakarta',
    'solo',
    'surakarta',
)

HTN_WIKI_SEEDS = (
    'Mahkamah Konstitusi Republik Indonesia',
    'Undang-Undang Dasar Negara Republik Indonesia Tahun 1945',
    'Dewan Perwakilan Rakyat Republik Indonesia',
    'Otonomi daerah di Indonesia',
    'Sistem presidensial',
    'Pemilihan umum di Indonesia',
    'Hak uji materiil',
    'Komisi Yudisial Republik Indonesia',
    'Majelis Permusyawaratan Rakyat Republik Indonesia',
    'Dewan Perwakilan Daerah Republik Indonesia',
    'Peraturan Pemerintah Pengganti Undang-Undang',
    'Mahkamah Agung Republik Indonesia',
    'Badan Pemeriksa Keuangan Republik Indonesia',
    'Pemisahan kekuasaan',
    'Negara hukum',
    'Kedaulatan rakyat',
    'Hierarki peraturan perundang-undangan di Indonesia',
    'Komisi Pemilihan Umum',
    'Badan Pengawas Pemilihan Umum',
    'Komisi Pemberantasan Korupsi Republik Indonesia',
    'Kementerian di Indonesia',
    'Pemerintahan daerah di Indonesia',
    'Asas-asas umum pemerintahan yang baik',
    'Hak asasi manusia di Indonesia',
    'Peradilan tata usaha negara',
)

JAWA_WIKI_SEEDS = (
    'Majapahit',
    'Kesultanan Mataram',
    'Kerajaan Singhasari',
    'Kerajaan Sunda',
    'Kesultanan Demak',
    'Kerajaan Medang',
    'Kerajaan Kadiri',
    'Primbon',
    'Kejawen',
    'Wayang kulit',
    'Keris',
    'Babad Tanah Jawi',
    'Serat Centhini',
    'Serat Wedhatama',
    'Sumpah Palapa',
    'Sekaten',
    'Ruwatan',
    'Gamelan Jawa',
    'Aksara Jawa',
    'Kalender Jawa',
    'Macapat',
    'Wali Sanga',
    'Borobudur',
    'Candi Prambanan',
    'Perjanjian Giyanti',
    'Perang Diponegoro',
    'Sihir hitam',
    'Nyi Roro Kidul',
    'Gunung Lawu',
    'Keraton Ngayogyakarta Hadiningrat',
    'Keraton Surakarta Hadiningrat',
    'Bedhaya',
    'Batik',
    'Reog',
    'Ludruk',
    'Ketoprak',
    'Selametan',
    'Merti desa',
    'Kerajaan Pajang',
    'Kerajaan Blambangan',
)

STOP_WORDS = frozenset({
    'dan', 'yang', 'dari', 'atau', 'untuk', 'pada', 'dalam', 'dengan', 'adalah',
    'tahun', 'indonesia', 'republik', 'bahasa', 'berita', 'sejarah', 'budaya',
    'hukum', 'tentang', 'sistem', 'kerajaan', 'kesultanan', 'di', 'ke', 'se',
})

CATEGORY_TRANSLATIONS = {
    'Hukum Tata Negara': 'Constitutional Law',
    'Sejarah & Budaya Jawa': 'Javanese Cultural History',
    'Cerita Fiksi': 'Short Fiction',
}

CREDIBLE_DOMAINS = (
    'mkri.id',
    'peraturan.bpk.go.id',
    'jdih.',
    'dpr.go.id',
    'mahkamahagung.go.id',
    'kpu.go.id',
    'bawaslu.go.id',
    'setneg.go.id',
    'setkab.go.id',
    '.go.id',
    '.ac.id',
    '.edu',
    'hukumonline.com',
    'kompas.com',
    'tempo.co',
    'antaranews.com',
    'cnnindonesia.com',
    'bbc.com',
    'britannica.com',
    'wikipedia.org',
)

BROWSER_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36'
)
VERIFY_USER_AGENT = 'Mozilla/5.0 (compatible; khoharrohman-factcheck/1.0; +https://khoharrohman.my.id)'


def today_wib_date() -> date:
    return datetime.now(WIB).date()


def today_wib() -> str:
    return today_wib_date().isoformat()


def build_model_chain(requested_model: str) -> list[str]:
    model = (requested_model or DEFAULT_MODEL).strip().lower()
    if model not in MODEL_FALLBACK_CHAINS:
        allowed = ', '.join(ALLOWED_MODELS)
        raise ValueError(
            f"Model '{requested_model}' is not allowed. "
            f"Only high-tier models are permitted (never Flash): {allowed}."
        )
    return list(MODEL_FALLBACK_CHAINS[model])


def build_gemini_endpoint(api_key: str, model: str = DEFAULT_MODEL) -> str:
    cleaned_model = model.strip() or DEFAULT_MODEL
    return f'https://generativelanguage.googleapis.com/v1beta/models/{cleaned_model}:generateContent'


def build_gemini_endpoints(api_key: str, model: str = DEFAULT_MODEL) -> list[str]:
    cleaned_model = model.strip() or DEFAULT_MODEL
    ai_studio = f'https://generativelanguage.googleapis.com/v1beta/models/{cleaned_model}:generateContent'
    if api_key.strip().startswith('AQ.'):
        vertex_express = f'https://aiplatform.googleapis.com/v1/publishers/google/models/{cleaned_model}:generateContent'
        return [ai_studio, vertex_express]
    return [ai_studio]


def resolve_rubric(kind_arg: str, category_arg: str, current_date: date, slot_offset: int = 0) -> tuple[str, str, str]:
    kind_clean = (kind_arg or 'auto').strip().lower()
    cat_clean = (category_arg or '').strip()

    if kind_clean == 'auto' and not cat_clean:
        slot = (current_date.toordinal() + int(slot_offset)) % 3
        if slot == 0:
            return ('nonfiksi', 'Hukum Tata Negara', 'Constitutional Law')
        if slot == 1:
            return ('nonfiksi', 'Sejarah & Budaya Jawa', 'Javanese Cultural History')
        return ('fiksi', 'Cerita Fiksi', 'Short Fiction')

    if kind_clean == 'auto':
        lower_cat = cat_clean.lower()
        kind_clean = 'fiksi' if 'fiksi' in lower_cat and 'nonfiksi' not in lower_cat else 'nonfiksi'

    if kind_clean not in ('nonfiksi', 'fiksi'):
        raise ValueError("Field 'kind' must be 'auto', 'nonfiksi', or 'fiksi'.")

    if not cat_clean:
        cat_clean = 'Cerita Fiksi' if kind_clean == 'fiksi' else 'Hukum Tata Negara'

    cat_en = CATEGORY_TRANSLATIONS.get(cat_clean, '')
    return (kind_clean, cat_clean, cat_en)


def sanitize_dashes(text: str) -> str:
    if '\u2014' not in text and '\u2013' not in text:
        return text
    cleaned = re.sub(r'(\d)\s*[\u2014\u2013]\s*(\d)', r'\1-\2', text)
    cleaned = re.sub(r'\s+[\u2014\u2013]\s+', ', ', cleaned)
    cleaned = re.sub(r'[\u2014\u2013]', ' - ', cleaned)
    cleaned = re.sub(r',\s*,', ',', cleaned)
    return cleaned


def sanitize_value(value):
    if isinstance(value, str):
        return sanitize_dashes(value)
    if isinstance(value, list):
        return [sanitize_value(item) for item in value]
    if isinstance(value, dict):
        return {k: sanitize_value(v) for k, v in value.items()}
    return value


def extract_json_object(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    if cleaned.startswith('```'):
        cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned, flags=re.I)
        cleaned = re.sub(r'\s*```$', '', cleaned)
    start = cleaned.find('{')
    end = cleaned.rfind('}')
    if start == -1 or end == -1 or end <= start:
        raise ValueError('Gemini response did not contain a valid JSON object.')
    return json.loads(cleaned[start:end + 1], strict=False)


def extract_raw_grounded_chunks(response_data: dict) -> list[dict]:
    candidates = response_data.get('candidates') or []
    if not candidates:
        return []
    metadata = candidates[0].get('groundingMetadata') or {}
    chunks = metadata.get('groundingChunks') or []
    out: list[dict] = []
    seen: set[str] = set()

    for chunk in chunks:
        web = chunk.get('web') if isinstance(chunk, dict) else None
        if not isinstance(web, dict):
            continue
        uri = str(web.get('uri') or '').strip()
        title = str(web.get('title') or '').strip()
        if not uri.startswith(('https://', 'http://')) or not title:
            continue
        if uri in seen:
            continue
        seen.add(uri)
        out.append({'label': sanitize_dashes(title), 'url': uri})
    return out


def source_credibility_rank(url: str) -> int:
    try:
        host = (urllib.parse.urlparse(url).hostname or '').lower()
    except ValueError:
        return len(CREDIBLE_DOMAINS) + 1
    for idx, pattern in enumerate(CREDIBLE_DOMAINS):
        if pattern.startswith('.'):
            if host.endswith(pattern):
                return idx
        elif host == pattern or host.endswith('.' + pattern) or pattern in host:
            return idx
    return len(CREDIBLE_DOMAINS)


def normalize_url_key(url: str) -> str:
    try:
        parsed = urllib.parse.urlparse(url.strip())
        path = parsed.path.rstrip('/')
        return urllib.parse.urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, '', parsed.query, ''))
    except ValueError:
        return url.strip()


def verify_source_url(url: str, timeout: int = 12) -> tuple[bool, str]:
    """Check that a grounded URL resolves and responds with HTTP 200..399.
    Returns (is_live, final_url).
    """
    if not url.startswith(('https://', 'http://')):
        return (False, '')

    for method, extra_headers in (
        ('HEAD', {}),
        ('GET', {'Range': 'bytes=0-1023'}),
    ):
        headers = {'User-Agent': VERIFY_USER_AGENT, **extra_headers}
        req = urllib.request.Request(url, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, 'status', None)
                if status is None and hasattr(resp, 'getcode'):
                    status = resp.getcode()
                final_url = resp.geturl() if hasattr(resp, 'geturl') else url
                if status is not None and 200 <= int(status) < 400 and final_url.startswith(('https://', 'http://')):
                    return (True, final_url)
                return (False, '')
        except urllib.error.HTTPError as exc:
            if method == 'HEAD' and exc.code in (403, 405, 501):
                continue
            return (False, '')
        except Exception:
            if method == 'HEAD':
                continue
            return (False, '')
    return (False, '')


def collect_verified_grounded_sources(raw_chunks: list[dict], max_sources: int = 6) -> list[dict]:
    """Only keep live verified URLs that came directly from Google Search grounding metadata.
    Never accepts raw URLs fabricated by the model text.
    """
    verified: list[dict] = []
    seen_final: set[str] = set()

    for chunk in raw_chunks:
        label = str(chunk.get('label') or '').strip()
        raw_url = str(chunk.get('url') or '').strip()
        if not label or not raw_url:
            continue
        is_live, final_url = verify_source_url(raw_url)
        if not is_live or not final_url:
            continue
        if 'vertexaisearch.cloud.google.com/grounding-api-redirect' in final_url:
            # Keep only if we have no resolved non-redirect URL; still HTTP 200..399
            norm_key = normalize_url_key(final_url)
        else:
            norm_key = normalize_url_key(final_url)
        if norm_key in seen_final:
            continue
        seen_final.add(norm_key)
        verified.append({'label': sanitize_dashes(label), 'url': final_url})

    verified.sort(key=lambda item: (
        1 if 'vertexaisearch.cloud.google.com/grounding-api-redirect' in item['url'] else 0,
        source_credibility_rank(item['url']),
    ))
    return verified[:max_sources]


def _significant_tokens(text: str) -> set[str]:
    words = re.findall(r'[a-z0-9]+', (text or '').lower())
    return {w for w in words if len(w) >= 4 and w not in STOP_WORDS}


def _host_label(url: str) -> str:
    try:
        host = (urllib.parse.urlparse(url).hostname or '').lower()
    except ValueError:
        return 'Sumber'
    if 'antaranews.com' in host:
        return 'ANTARA News'
    if 'bbc.com' in host or 'bbci.co.uk' in host:
        return 'BBC News Indonesia'
    if 'cnnindonesia.com' in host:
        return 'CNN Indonesia'
    if 'wikipedia.org' in host:
        return 'Wikipedia Bahasa Indonesia'
    if 'tempo.co' in host:
        return 'Tempo'
    return host.removeprefix('www.') or 'Sumber'


def fetch_html_article_text(url: str, max_chars: int = 2200, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={'User-Agent': BROWSER_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, 'status', None) or (resp.getcode() if hasattr(resp, 'getcode') else 200)
            if not (200 <= int(status) < 400):
                return ''
            raw = resp.read().decode('utf-8', errors='replace')
    except Exception:
        return ''

    cleaned = re.sub(r'<(script|style|noscript|header|nav|footer)\b[^>]*>.*?</\1>', ' ', raw, flags=re.S | re.I)
    paras = re.findall(r'<p\b[^>]*>(.*?)</p>', cleaned, flags=re.S | re.I)
    pieces: list[str] = []
    total = 0
    for p in paras:
        txt = html.unescape(re.sub(r'<[^>]+>', ' ', p))
        txt = re.sub(r'\s+', ' ', txt).strip()
        if len(txt) <= 55:
            continue
        if any(skip in txt.lower() for skip in ('search history', 'copyright', 'hak cipta', 'baca juga:', 'advertisement', 'cookie')):
            continue
        pieces.append(sanitize_dashes(txt))
        total += len(txt) + 1
        if total >= max_chars:
            break
    return ' '.join(pieces)[:max_chars].strip()


def fetch_wikipedia_id_sources(query: str, limit: int = 3, max_chars: int = 2400) -> list[dict]:
    if not query or not query.strip():
        return []
    encoded_q = urllib.parse.quote(query.strip())
    search_url = (
        f'https://id.wikipedia.org/w/api.php?action=query&list=search'
        f'&srsearch={encoded_q}&srlimit={max(limit, 4)}&format=json'
    )
    req = urllib.request.Request(search_url, headers={'User-Agent': VERIFY_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode('utf-8'))
    except Exception:
        return []

    hits = (data.get('query') or {}).get('search') or []
    results: list[dict] = []
    seen: set[str] = set()
    for hit in hits:
        if len(results) >= limit:
            break
        title = str(hit.get('title') or '').strip()
        if not title or title.lower() in seen:
            continue
        seen.add(title.lower())
        encoded_t = urllib.parse.quote(title)
        detail_url = (
            f'https://id.wikipedia.org/w/api.php?action=query&prop=extracts|info'
            f'&inprop=url&explaintext=1&exchars={max_chars}&titles={encoded_t}&format=json'
        )
        req2 = urllib.request.Request(detail_url, headers={'User-Agent': VERIFY_USER_AGENT})
        try:
            with urllib.request.urlopen(req2, timeout=12) as resp2:
                d2 = json.loads(resp2.read().decode('utf-8'))
            pages = (d2.get('query') or {}).get('pages') or {}
            page = next(iter(pages.values()), {})
        except Exception:
            continue
        fullurl = str(page.get('fullurl') or '').strip()
        extract = sanitize_dashes(re.sub(r'\s+', ' ', str(page.get('extract') or '')).strip())
        if not fullurl.startswith('https://') or len(extract) < 200:
            continue
        is_live, final_url = verify_source_url(fullurl)
        if not is_live or not final_url:
            continue
        results.append({
            'label': sanitize_dashes(f'Wikipedia Bahasa Indonesia: {title}'),
            'url': final_url,
            'snippet': extract[:max_chars],
        })
    return results


def fetch_rss_sources(
    feed_urls: tuple[str, ...],
    keywords: tuple[str, ...],
    existing_titles_lower: list[str],
    topic: str = '',
    limit: int = 2,
) -> list[dict]:
    topic_tokens = _significant_tokens(topic)
    existing_token_sets = [_significant_tokens(t) for t in existing_titles_lower]
    candidates: list[dict] = []

    for feed_url in feed_urls:
        req = urllib.request.Request(feed_url, headers={'User-Agent': BROWSER_USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = resp.read()
            root = ET.fromstring(raw)
        except Exception:
            continue

        for item in root.findall('.//item')[:30]:
            title = sanitize_dashes(re.sub(r'\s+', ' ', (item.findtext('title') or '').strip()))
            link = (item.findtext('link') or '').strip().split('?')[0]
            desc = sanitize_dashes(html.unescape(re.sub(r'<[^>]+>', ' ', (item.findtext('description') or '').strip())))
            if not title or not link.startswith(('https://', 'http://')):
                continue

            item_tokens = _significant_tokens(title)
            if item_tokens and any(
                len(item_tokens & ex) >= max(2, min(len(item_tokens), len(ex)) * 0.6)
                for ex in existing_token_sets
                if ex
            ):
                continue

            blob = f'{title} {desc}'.lower()
            score = 0
            if topic_tokens:
                overlap = len(item_tokens & topic_tokens) + sum(1 for tok in topic_tokens if tok in blob)
                if overlap == 0:
                    continue
                score += overlap * 10
            kw_hits = sum(1 for kw in keywords if kw in blob)
            if not topic_tokens and kw_hits == 0:
                continue
            score += kw_hits
            candidates.append({'score': score, 'title': title, 'link': link})

    candidates.sort(key=lambda c: c['score'], reverse=True)
    verified: list[dict] = []
    seen_urls: set[str] = set()
    for cand in candidates:
        if len(verified) >= limit:
            break
        norm = normalize_url_key(cand['link'])
        if norm in seen_urls:
            continue
        is_live, final_url = verify_source_url(cand['link'])
        if not is_live or not final_url:
            continue
        snippet = fetch_html_article_text(final_url, max_chars=2200)
        if len(snippet) < 200:
            continue
        seen_urls.add(normalize_url_key(final_url))
        verified.append({
            'label': sanitize_dashes(f"{_host_label(final_url)}: {cand['title']}"),
            'url': final_url,
            'snippet': snippet,
        })
    return verified


def _pick_unused_seed(seeds: tuple[str, ...], existing_items: list[dict], slot_offset: int) -> str:
    used_blobs = [
        f"{item.get('title', '')} {item.get('slug', '')}".lower()
        for item in existing_items
        if isinstance(item, dict)
    ]
    used_token_sets = [_significant_tokens(b) for b in used_blobs]
    total = len(seeds)
    start_idx = (slot_offset + len(existing_items)) % total
    for step in range(total):
        candidate = seeds[(start_idx + step) % total]
        c_tokens = _significant_tokens(candidate)
        if not c_tokens:
            return candidate
        already_used = any(
            len(c_tokens & u) >= max(2, len(c_tokens))
            or (len(c_tokens) == 1 and next(iter(c_tokens)) in blob)
            for u, blob in zip(used_token_sets, used_blobs)
        )
        if not already_used:
            return candidate
    return seeds[start_idx]


def gather_free_web_grounding(
    category: str,
    topic: str,
    existing_items: list[dict],
    slot_offset: int = 0,
    min_sources: int = DEFAULT_MIN_SOURCES,
) -> tuple[list[dict], str, str]:
    """Fetch live verified sources from public Indonesian RSS feeds and Wikipedia ID API.
    Used when Gemini built-in google_search grounding hits Free Tier quota (HTTP 429).
    Returns (verified_sources_no_snippet, evidence_text, topic_hint).
    """
    existing_titles_lower = [
        str(item.get('title') or '').lower()
        for item in existing_items
        if isinstance(item, dict) and item.get('title')
    ]
    is_jawa = any(k in (category or '').lower() for k in ('jawa', 'sunda', 'budaya', 'sejarah'))
    topic_clean = (topic or '').strip()
    collected: list[dict] = []
    seen_urls: set[str] = set()

    def add_items(items: list[dict]) -> None:
        for it in items:
            norm = normalize_url_key(it['url'])
            if norm in seen_urls:
                continue
            seen_urls.add(norm)
            collected.append(it)

    if is_jawa:
        chosen_seed = topic_clean or _pick_unused_seed(JAWA_WIKI_SEEDS, existing_items, slot_offset)
        topic_hint = chosen_seed
        add_items(fetch_wikipedia_id_sources(chosen_seed, limit=3, max_chars=2400))
        if len(collected) < 3:
            add_items(fetch_rss_sources(JAWA_RSS_FEEDS, JAWA_KEYWORDS, existing_titles_lower, topic=chosen_seed, limit=1))
        if len(collected) < min_sources:
            fallback_seed = _pick_unused_seed(JAWA_WIKI_SEEDS, existing_items, slot_offset + 7)
            add_items(fetch_wikipedia_id_sources(fallback_seed, limit=2, max_chars=2200))
    else:
        chosen_seed = topic_clean or _pick_unused_seed(HTN_WIKI_SEEDS, existing_items, slot_offset)
        rss_items = fetch_rss_sources(HTN_RSS_FEEDS, HTN_KEYWORDS, existing_titles_lower, topic=topic_clean, limit=2)
        add_items(rss_items)
        wiki_query = topic_clean or (rss_items[0]['label'].split(':', 1)[-1].strip() if rss_items else chosen_seed)
        add_items(fetch_wikipedia_id_sources(wiki_query, limit=2, max_chars=2400))
        if len(collected) < min_sources + 1:
            add_items(fetch_wikipedia_id_sources(chosen_seed, limit=2, max_chars=2400))
        topic_hint = topic_clean or (
            f"Analisis berbasis isu hukum/kebijakan terkini dan rujukan konstitusi: {rss_items[0]['label'].split(':', 1)[-1].strip()}"
            if rss_items
            else chosen_seed
        )

    collected = collected[:5]
    if len(collected) < min_sources:
        raise RuntimeError(
            f'Live web grounding fallback failed: only {len(collected)} verified live source(s) '
            f'gathered (minimum required: {min_sources}).'
        )

    evidence_blocks = []
    for idx, src in enumerate(collected, start=1):
        evidence_blocks.append(
            f"[Sumber {idx}] {src['label']}\nURL: {src['url']}\nKutipan terverifikasi:\n{src['snippet']}"
        )
    evidence_text = '\n\n'.join(evidence_blocks)
    verified_sources = [{'label': s['label'], 'url': s['url']} for s in collected]
    return (verified_sources, evidence_text, topic_hint)


def gather_revision_web_evidence(existing_article: dict, min_sources: int = DEFAULT_MIN_SOURCES) -> tuple[list[dict], str]:
    collected: list[dict] = []
    seen_urls: set[str] = set()
    for prev_src in (existing_article.get('sources') or []):
        if not isinstance(prev_src, dict):
            continue
        label = str(prev_src.get('label') or '').strip()
        raw_url = str(prev_src.get('url') or '').strip()
        if not label or not raw_url:
            continue
        is_live, final_url = verify_source_url(raw_url)
        if not is_live or not final_url:
            continue
        norm = normalize_url_key(final_url)
        if norm in seen_urls:
            continue
        snippet = fetch_html_article_text(final_url, max_chars=2000)
        if len(snippet) < 120:
            snippet = f'Sumber resmi terverifikasi: {label} ({final_url}).'
        seen_urls.add(norm)
        collected.append({'label': sanitize_dashes(label), 'url': final_url, 'snippet': snippet})

    if len(collected) < min_sources:
        wiki_q = str(existing_article.get('title') or existing_article.get('category') or '').strip()
        for src in fetch_wikipedia_id_sources(wiki_q, limit=3, max_chars=2200):
            norm = normalize_url_key(src['url'])
            if norm not in seen_urls:
                seen_urls.add(norm)
                collected.append(src)

    collected = collected[:5]
    if len(collected) < min_sources:
        raise RuntimeError(
            f'Strict grounding gate failed during revision: only {len(collected)} live verified source(s) '
            f'found (minimum required: {min_sources}).'
        )
    evidence_text = '\n\n'.join(
        f"[Sumber {idx}] {s['label']}\nURL: {s['url']}\nKutipan terverifikasi:\n{s['snippet']}"
        for idx, s in enumerate(collected, start=1)
    )
    return ([{'label': s['label'], 'url': s['url']} for s in collected], evidence_text)


def _post_json(url: str, body: dict, headers: dict, timeout: int = 90) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
        headers=headers,
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode('utf-8')
        return json.loads(raw) if raw.strip() else {}


def call_gemini_with_fallback(
    api_key: str,
    model_chain: list[str],
    prompt: str,
    kind: str,
    temperature: float,
    require_grounding: bool = True,
) -> tuple[dict, str]:
    headers = {
        'Content-Type': 'application/json',
        'x-goog-api-key': api_key.strip(),
    }
    body: dict = {
        'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
        'generationConfig': {
            'temperature': temperature,
            'maxOutputTokens': 24576,
        },
    }
    if kind == 'nonfiksi' and require_grounding:
        body['tools'] = [{'google_search': {}}]
    else:
        body['generationConfig']['responseMimeType'] = 'application/json'

    failures: list[str] = []
    for model in model_chain:
        endpoints = build_gemini_endpoints(api_key, model)
        for ep_idx, endpoint in enumerate(endpoints):
            retried_503 = False
            while True:
                try:
                    resp = _post_json(endpoint, body, headers)
                    return (resp, model)
                except urllib.error.HTTPError as exc:
                    status = exc.code
                    if status == 503 and not retried_503:
                        retried_503 = True
                        print(
                            f"Model '{model}' busy (HTTP 503); retrying once in 4s.",
                            file=sys.stderr,
                        )
                        time.sleep(4)
                        continue
                    if status in (401, 403) and ep_idx + 1 < len(endpoints):
                        print(
                            f"Model '{model}' returned HTTP {status} on primary endpoint; trying fallback endpoint.",
                            file=sys.stderr,
                        )
                        break
                    if status in (400, 401, 403, 404, 429, 503):
                        print(
                            f"Model '{model}' unavailable (HTTP {status}); trying next model in allowed chain.",
                            file=sys.stderr,
                        )
                        failures.append(f'{model}:HTTP {status}')
                        ep_idx = len(endpoints)
                        break
                    err_body = exc.read().decode('utf-8', errors='replace')[:300]
                    raise RuntimeError(f"Gemini API failed on '{model}' with HTTP {status}: {err_body}") from exc
                except Exception as exc:
                    print(
                        f"Model '{model}' request failed ({type(exc).__name__}); trying next model.",
                        file=sys.stderr,
                    )
                    failures.append(f'{model}:{type(exc).__name__}')
                    ep_idx = len(endpoints)
                    break
            if ep_idx >= len(endpoints):
                break

    raise RuntimeError(
        'All allowed Gemini models failed (refusing to fall back to Flash): ' + ', '.join(failures)
    )


def extract_model_text(response_data: dict) -> str:
    candidates = response_data.get('candidates') or []
    if not candidates:
        raise ValueError('Gemini response contained no candidates.')
    parts = (candidates[0].get('content') or {}).get('parts') or []
    texts = [
        str(p.get('text') or '')
        for p in parts
        if isinstance(p, dict) and p.get('text') and not p.get('thought')
    ]
    combined = '\n'.join(texts).strip()
    if not combined:
        raise ValueError('Gemini response contained empty text output.')
    return combined


SLOP_TITLE_PATTERNS = (
    (r':\s*dari\s+.+?\s+hingga\b', 'judul template "X: Dari Y hingga Z"'),
    (r':\s*from\s+.+?\s+to\b', 'template English title "X: From Y to Z"'),
    (r'^(?:jejak|menelusuri|menguak|dinamika|tantangan\s+dan\s+peluang)\b', 'pembuka judul template AI'),
    (r'^(?:tracing|delving|unveiling|navigating|the\s+tapestry\s+of)\b', 'English AI title opener'),
)

SLOP_EXCERPT_PATTERNS = (
    (r'^(?:menelusuri|mengulas|membahas|artikel\s+ini)\b', 'ringkasan dibuka kata kerja/meta template'),
    (r'^(?:exploring|delving|tracing|this\s+article)\b', 'English template excerpt opener'),
    (r'di\s+antara\s+.+?\s+dan\s+.+?,\s+keduanya\s+berhadapan\s+dengan', 'ringkasan fiksi template "Di antara X dan Y, keduanya berhadapan dengan..."'),
)

SLOP_ID_PATTERNS = (
    (r'di\s+era\s+digital', 'klise "di era digital"'),
    (r'(?:tidak|tak)\s+(?:dapat|bisa)\s+dipungkiri', 'klise "tidak dapat dipungkiri"'),
    (r'menarik\s+untuk\s+dicermati', 'klise "menarik untuk dicermati"'),
    (r'sebagai\s+kesimpulan', 'klise "sebagai kesimpulan"'),
    (r'hal\s+ini\s+menjadi\s+sorotan', 'klise "hal ini menjadi sorotan"'),
    (r'bukan\s+(?:sekadar|hanya|karena)\s+[^.!?]{2,80},?\s+(?:melainkan|tetapi)', 'pola paralelisme negatif "Bukan sekadar/karena X, melainkan Y"'),
    (r'menelusuri\s+lintasan', 'frasa template "menelusuri lintasan"'),
    (r'babak\s+penting\s+dalam', 'klise "babak penting dalam"'),
    (r'untuk\s+memahami\s+[^.!?]{2,60},\s+konteks', 'transisi kaku "Untuk memahami X, konteks..."'),
    (r'tak\s+lekang\s+oleh\s+waktu', 'klise "tak lekang oleh waktu"'),
    (r'menghela\s+napas\s+panjang', 'klise fiksi LLM "menghela napas panjang"'),
    (r'rahang(?:nya)?\s+mengeras', 'klise fiksi LLM "rahangnya mengeras"'),
    (r'menelan\s+ludah', 'klise fiksi LLM "menelan ludah"'),
    (r'tersenyum\s+tipis\s+yang\s+nyaris', 'klise fiksi LLM "tersenyum tipis yang nyaris..."'),
    (r'hening\s+menyelimuti', 'klise fiksi LLM "hening menyelimuti"'),
    (r'lebih\s+berat\s+dari\s+[^.!?]{2,50}\s+mana\s+pun', 'metafora klise "lebih berat dari ... mana pun"'),
    (r'berhadapan\s+dengan\s+luka\s+lama', 'klise terapi "berhadapan dengan luka lama"'),
    (r'\bsecara\s+keseluruhan,', 'transisi buku teks "Secara keseluruhan,"'),
)

SLOP_EN_PATTERNS = (
    (r'\bdelv(?:e|es|ing)\b', 'English AI cliché "delve"'),
    (r'\btapestry\b', 'English AI cliché "tapestry"'),
    (r'\btestament\s+to\b', 'English AI cliché "testament to"'),
    (r'\bunderscor(?:e|es|ing)\b', 'English AI cliché "underscore"'),
    (r'\bnavigat(?:e|ing)\s+the\b', 'English AI cliché "navigating the"'),
    (r'\bpivotal\b', 'English AI cliché "pivotal"'),
    (r'\bmyriad\b', 'English AI cliché "myriad"'),
    (r'\bit\s+is\s+worth\s+noting\b', 'English AI cliché "it is worth noting"'),
    (r'\bmore\s+than\s+just\b', 'English AI cliché "more than just"'),
    (r'\bnot\s+(?:just|only|merely)\s+[^.!?]{2,80},?\s+but\b', 'English negative parallelism "not just X, but Y"'),
    (r'\bjaw\s+tightened\b', 'English fiction cliché "jaw tightened"'),
    (r'\bswallowed\s+hard\b', 'English fiction cliché "swallowed hard"'),
    (r'\bhung\s+heavy\s+in\s+the\s+air\b', 'English fiction cliché "hung heavy in the air"'),
    (r'\bin\s+today\'?s\b', 'English AI cliché "in today\'s"'),
    (r'\bin\s+conclusion\b', 'English AI cliché "in conclusion"'),
    (r'\bfaint\s+smile\b', 'English fiction cliché "faint smile"'),
)

WIKI_OPENING_PATTERNS = (
    (r'^[^.]{3,55},\s+atau\s+[^.]{2,45}\s+dalam\s+bahasa\s+', 'pembuka ensiklopedia ala Wikipedia "X, atau Y dalam bahasa Z, ..."'),
    (r'\badalah\s+(?:sebuah\s+)?(?:kerajaan|lembaga|organisasi|sistem)\s+[^.]{0,30}\s+yang\s+pernah\s+berdiri', 'pembuka definisi Wikipedia "...adalah ... yang pernah berdiri"'),
)


def detect_ai_slop(article: dict) -> list[str]:
    """Deterministically detect Indonesian & English AI-slop tells, template titles,
    Wikipedia-copy openings, and LLM fiction clichés. Returns deduplicated messages (max 12).
    """
    if not isinstance(article, dict):
        return []

    findings: list[str] = []
    seen: set[str] = set()

    def add_flag(label: str, sample: str = '') -> None:
        key = label.lower()
        if key in seen:
            return
        seen.add(key)
        clean_sample = re.sub(r'\s+', ' ', sample).strip()
        if clean_sample:
            findings.append(f'{label}: "{clean_sample[:70]}"')
        else:
            findings.append(label)

    kind = str(article.get('kind') or 'nonfiksi').strip().lower()
    title_id = str(article.get('title') or '').strip()
    title_en = str(article.get('titleEn') or '').strip()
    excerpt_id = str(article.get('excerpt') or '').strip()
    excerpt_en = str(article.get('excerptEn') or '').strip()

    for pat, label in SLOP_TITLE_PATTERNS:
        if title_id and re.search(pat, title_id, flags=re.I):
            add_flag(label, title_id)
        if title_en and re.search(pat, title_en, flags=re.I):
            add_flag(label, title_en)

    for pat, label in SLOP_EXCERPT_PATTERNS:
        if excerpt_id and re.search(pat, excerpt_id, flags=re.I):
            add_flag(label, excerpt_id)
        if excerpt_en and re.search(pat, excerpt_en, flags=re.I):
            add_flag(label, excerpt_en)

    id_chunks: list[str] = [title_id, excerpt_id]
    en_chunks: list[str] = [title_en, excerpt_en]
    first_para_id = ''

    for block in (article.get('paragraphs') or []):
        if isinstance(block, str):
            id_chunks.append(block)
            if not first_para_id and block.strip():
                first_para_id = block.strip()
        elif isinstance(block, dict):
            btype = block.get('type', 'paragraph')
            txt_id = str(block.get('text') or '').strip()
            txt_en = str(block.get('textEn') or '').strip()
            if txt_id:
                id_chunks.append(txt_id)
                if btype == 'paragraph' and not first_para_id:
                    first_para_id = txt_id
            if txt_en:
                en_chunks.append(txt_en)

    id_blob = '\n'.join(c for c in id_chunks if c)
    en_blob = '\n'.join(c for c in en_chunks if c)

    if '\u2014' in id_blob or '\u2013' in id_blob or '\u2014' in en_blob or '\u2013' in en_blob:
        add_flag('mengandung em-dash atau en-dash terlarang')

    if kind == 'nonfiksi' and first_para_id:
        for pat, label in WIKI_OPENING_PATTERNS:
            m = re.search(pat, first_para_id, flags=re.I)
            if m:
                add_flag(label, m.group(0))

    for pat, label in SLOP_ID_PATTERNS:
        m = re.search(pat, id_blob, flags=re.I)
        if m:
            add_flag(label, m.group(0))

    for pat, label in SLOP_EN_PATTERNS:
        m = re.search(pat, en_blob, flags=re.I)
        if m:
            add_flag(label, m.group(0))

    return findings[:12]


def build_prompt(
    kind: str,
    category: str,
    category_en: str,
    topic: str,
    existing_items: list[dict],
    current_date: str,
    grounded_evidence: str = '',
) -> str:
    recent_titles = [
        f"- {item.get('title', '').strip()} (slug: {item.get('slug', '').strip()})"
        for item in existing_items[:80]
        if item.get('title')
    ]
    existing_block = '\n'.join(recent_titles) if recent_titles else '- (belum ada artikel)'
    topic_instruction = (
        f'Fokuskan tulisan pada topik spesifik berikut: "{topic.strip()}".'
        if topic and topic.strip()
        else 'Pilih satu topik segar, tajam, relevan, dan belum pernah dibahas pada daftar artikel yang sudah terbit.'
    )

    evidence_section = ''
    if kind == 'nonfiksi':
        voice_rules = (
            'GAYA ANTI-AI-SLOP (WAJIB): Tulis seperti esais atau kolumnis cetak Indonesia yang tajam (gaya kolom Kompas, Tempo, atau Tirto), '
            'BUKAN ringkasan Wikipedia dan BUKAN penjelasan bot AI. '
            'Mulai paragraf pertama langsung dari peristiwa konkret, ketegangan hukum, konsekuensi politik/sejarah, atau pengamatan spesifik dari bahan sumber. '
            'DILARANG membuka dengan definisi ensiklopedia seperti "X, atau Y dalam bahasa Z, adalah..." atau "...yang pernah berdiri...". '
            'DILARANG memakai judul formula ber-titik dua seperti "Jejak X: Dari Y hingga Z", "Tradisi X dan Ujian Y", atau "Dinamika...". '
            'DILARANG membuka ringkasan (excerpt) dengan "Menelusuri...", "Mengulas...", "Membahas...", atau "Artikel ini...". '
            'DILARANG memakai subjudul generik seperti "Akar Sejarah...", "Ingatan Kolektif...", atau "Tantangan dan Peluang"; pakai subjudul spesifik yang membawa informasi. '
            'DILARANG memakai paralelisme negatif ("Bukan sekadar X, melainkan Y" / "Not just X, but Y") dan transisi buku teks ("Untuk memahami...", "Secara keseluruhan,", "babak penting dalam"). '
            'Variasikan panjang kalimat secara alami (padukan kalimat pendek tajam 7-12 kata dengan kalimat sedang 15-24 kata). '
            'Untuk versi Bahasa Inggris (titleEn, excerptEn, textEn), hindari kata AI slop seperti delve, tapestry, testament to, pivotal, underscores, navigating the, myriad, more than just, in today\'s, in conclusion.'
        )
        if grounded_evidence.strip():
            style_guide = (
                'Tulis esai nonfiksi yang bernas, akurat, berimbang, dan enak dibaca. '
                'Gunakan 6 sampai 9 blok isi yang terdiri dari paragraf analitis serta 2 sampai 3 subjudul spesifik (type: "heading"). '
                'WAJIB HANYA menuliskan fakta, nomor UU/pasal, nomor putusan pengadilan, tanggal, tahun sejarah, angka, dan nama tokoh '
                'yang TERCANTUM secara eksplisit dalam BAHAN REFERENSI TERVERIFIKASI di bawah. Jangan menambahkan klaim faktual/angka/nomor '
                'di luar bahan tersebut. Jika tidak ada dalam bahan, jangan ditulis. Biarkan "sources": [] karena sistem otomatis memasang '
                'URL terverifikasi.'
            )
            evidence_section = f'\n\nBAHAN REFERENSI TERVERIFIKASI (sumber langsung HTTP 200):\n{grounded_evidence.strip()}\n'
        else:
            style_guide = (
                'Tulis esai nonfiksi yang bernas, akurat, berimbang, dan enak dibaca. '
                'Gunakan 6 sampai 9 blok isi yang terdiri dari paragraf analitis serta 2 sampai 3 subjudul spesifik (type: "heading"). '
                'WAJIB hanya menuliskan fakta, nomor UU/pasal, nomor putusan pengadilan, tanggal, dan nama tokoh yang terverifikasi '
                'melalui hasil pencarian Google Search. Jika suatu detail angka/tanggal tidak pasti, jangan menebak dan jangan ditulis. '
                'Prioritaskan sumber resmi (.go.id, mkri.id, peraturan.bpk.go.id, .ac.id) dan media kredibel.'
            )
    else:
        voice_rules = (
            'GAYA ANTI-AI-SLOP FIKSI (WAJIB): Tulis cerpen sastra Indonesia yang kering, tertahan, dan hidup secara psikologis (gaya cerpen Koran Kompas, Ahmad Tohari, atau Budi Darma) '
            'dengan latar Jawa atau Sunda yang wajar, bukan eksotis berlebihan. '
            'DILARANG memakai klise tubuh dan emosi ala LLM seperti "menghela napas panjang", "rahangnya mengeras", "menelan ludah pelan", '
            '"tersenyum tipis yang nyaris tak kelihatan", "hening menyelimuti", "kalimat itu jatuh lebih berat dari...", atau "berhadapan dengan luka lama" '
            '(juga di versi Inggris: jaw tightened, swallowed hard, faint smile, hung heavy in the air). '
            'DILARANG memakai pola "Bukan karena X, melainkan Y" atau "Bukan sekadar X, melainkan Y". '
            'DILARANG menumpuk 4 daftar bau/indrawi sekaligus di paragraf pertama. '
            'DILARANG menutup cerita dengan dialog yang menggurui, menyimpulkan tema, atau terdengar seperti konseling terapi. '
            'Variasikan panjang paragraf secara alami: campurkan ketukan pendek 2-3 kalimat dengan paragraf 4-5 kalimat, hindari tembok teks yang seragam.'
        )
        style_guide = (
            'Tulis cerita pendek fiksi sastra Indonesia yang tajam, berkarakter, dan membumi. '
            'Gunakan 6 sampai 9 blok paragraf (tanpa subjudul atau boleh maksimal 1 subjudul bagian) dengan dialog alami dan konflik manusiawi yang tidak dibuat-buat. '
            'Pastikan jelas sebagai karya fiksi imajinatif. Kosongkan array "sources" menjadi [].'
        )

    cat_en_hint = category_en or 'terjemahan kategori bahasa Inggris yang alami'

    return (
        f'Anda adalah editor dan penulis utama untuk laman resmi khoharrohman.my.id (penulis: Khohar Muhamad Fatahurrohman). '
        f'Tanggal hari ini (WIB): {current_date}.\n\n'
        f'Tugas: Buat 1 artikel dwibahasa (Bahasa Indonesia + terjemahan Bahasa Inggris alami) untuk rubrik berikut:\n'
        f'- kind: "{kind}"\n'
        f'- category: "{category}"\n'
        f'- categoryEn: "{cat_en_hint}"\n'
        f'- {topic_instruction}'
        f'{evidence_section}\n\n'
        f'Aturan editorial wajib:\n'
        f'1. {style_guide}\n'
        f'2. {voice_rules}\n'
        f'3. DILARANG memakai tanda em-dash (karakter garis panjang) atau en-dash di seluruh teks (gunakan koma, titik, titik dua, atau tanda hubung biasa "-").\n'
        f'4. Jangan mengulangi judul atau sudut bahasan artikel yang sudah ada berikut ini:\n{existing_block}\n\n'
        f'Keluarkan HANYA 1 objek JSON valid tanpa teks pengantar dan tanpa markdown fence tambahan, dengan skema persis seperti ini:\n'
        '{\n'
        '  "slug": "slug-huruf-kecil-kebab-case",\n'
        f'  "kind": "{kind}",\n'
        f'  "category": "{category}",\n'
        f'  "categoryEn": "{cat_en_hint}",\n'
        '  "title": "Judul Bahasa Indonesia",\n'
        '  "titleEn": "English Title",\n'
        '  "excerpt": "Ringkasan 1 sampai 2 kalimat Bahasa Indonesia.",\n'
        '  "excerptEn": "Concise 1 to 2 sentence English summary.",\n'
        '  "sources": [],\n'
        '  "paragraphs": [\n'
        '    {"type": "paragraph", "text": "Paragraf Bahasa Indonesia...", "textEn": "English paragraph..."},\n'
        '    {"type": "heading", "text": "Subjudul Indonesia", "textEn": "English Subheading"}\n'
        '  ]\n'
        '}'
    )


def build_factcheck_prompt(
    draft: dict,
    verified_sources: list[dict],
    current_date: str,
    grounded_evidence: str = '',
    slop_flags: list[str] | None = None,
) -> str:
    sources_text = '\n'.join(f"- {s['label']} ({s['url']})" for s in verified_sources)
    draft_json = json.dumps(draft, indent=2, ensure_ascii=False)
    evidence_block = (
        f'\n\nBAHAN REFERENSI TERVERIFIKASI (sumber langsung HTTP 200):\n{grounded_evidence.strip()}\n'
        if grounded_evidence.strip()
        else ''
    )
    verify_instruction = (
        '1. Periksa SETIAP nomor undang-undang, nomor pasal, nomor putusan pengadilan, tanggal, tahun sejarah, nama tokoh, nama lembaga, '
        'dan angka statistik HANYA terhadap bahan referensi terverifikasi di atas.'
        if grounded_evidence.strip()
        else '1. Periksa SETIAP nomor undang-undang, nomor pasal, nomor putusan pengadilan, tanggal, nama tokoh, nama lembaga, dan angka statistik '
        'menggunakan pencarian Google Search dan daftar sumber terverifikasi di atas.'
    )
    flags = list(slop_flags or [])
    if flags:
        flag_lines = '\n'.join(f'  * {item}' for item in flags)
        slop_section = (
            '\n\nAUDIT GAYA ANTI-AI-SLOP (WAJIB DIPERBAIKI DI `revisedArticle`):\n'
            f'{flag_lines}\n'
            'Tulis ulang bagian yang terdeteksi di atas (termasuk judul, pembuka ala Wikipedia, subjudul generik, '
            'transisi buku teks, paralelisme negatif, dan klise Bahasa Inggris) menjadi prosa manusiawi yang tajam dan ringkas '
            'seperti kolumnis cetak Indonesia, tanpa mengubah satu pun fakta dari sumber terverifikasi.\n'
        )
    else:
        slop_section = (
            '\n\nAUDIT GAYA ANTI-AI-SLOP:\n'
            'Pastikan `revisedArticle` bebas dari judul template "X: Dari Y hingga Z", pembuka ala Wikipedia, '
            'transisi "Secara keseluruhan," / "Untuk memahami...", pola "Bukan sekadar X, melainkan Y", '
            'dan klise Bahasa Inggris (delve, tapestry, testament, pivotal, underscores, more than just).\n'
        )

    return (
        f'Anda adalah editor pemeriksa fakta independen (fact-checker) dan editor bahasa anti-AI-slop untuk khoharrohman.my.id. Tanggal: {current_date}.\n\n'
        f'Daftar sumber terverifikasi (satu-satunya sumber resmi yang diakui):\n{sources_text}'
        f'{evidence_block}\n\n'
        f'Draf artikel yang harus diaudit:\n{draft_json}'
        f'{slop_section}\n\n'
        'Tugas audit:\n'
        f'{verify_instruction}\n'
        '2. Jika ada klaim/nomor/tanggal yang salah atau tidak dapat diverifikasi dalam sumber, perbaiki atau hapus/lunakkan klaim itu di `revisedArticle`, '
        'lalu catat ringkas di `corrections`.\n'
        '3. Jika draf memuat fabrikasi berat atau bertentangan dengan sumber terverifikasi, set `approved: false` dan `confidence: "low"`.\n'
        '4. DILARANG menggunakan tanda em-dash atau en-dash.\n'
        '5. Jangan menambahkan URL baru buatan sendiri ke `sources` (biarkan sistem memakai daftar sumber terverifikasi).\n\n'
        'Keluarkan HANYA 1 objek JSON valid dengan skema persis:\n'
        '{\n'
        '  "approved": true,\n'
        '  "confidence": "high",\n'
        '  "corrections": ["..."],\n'
        '  "warnings": ["..."],\n'
        '  "revisedArticle": { ... objek artikel lengkap sesuai skema draf ... }\n'
        '}'
    )


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def ensure_unique_slug(base_slug: str, existing_slugs: set[str], date_str: str) -> str:
    if base_slug not in existing_slugs:
        return base_slug
    dated = f'{base_slug}-{date_str}'
    if dated not in existing_slugs:
        return dated
    counter = 2
    while f'{base_slug}-{counter}' in existing_slugs:
        counter += 1
    return f'{base_slug}-{counter}'


def audit_nonfiksi_draft(
    api_key: str,
    model_used: str,
    model_chain: list[str],
    draft_payload: dict,
    verified_sources: list[dict],
    current_date: str,
    require_grounding: bool = True,
    grounded_evidence: str = '',
    slop_flags: list[str] | None = None,
) -> tuple[dict, dict]:
    detected_slop = list(slop_flags) if slop_flags is not None else detect_ai_slop(draft_payload)
    ordered_audit_chain = [model_used] + [m for m in model_chain if m != model_used]
    audit_prompt = build_factcheck_prompt(
        draft_payload,
        verified_sources,
        current_date,
        grounded_evidence=grounded_evidence,
        slop_flags=detected_slop,
    )
    audit_resp, audit_model = call_gemini_with_fallback(
        api_key=api_key,
        model_chain=ordered_audit_chain,
        prompt=audit_prompt,
        kind='nonfiksi',
        temperature=0.2,
        require_grounding=require_grounding,
    )
    audit_json = sanitize_value(extract_json_object(extract_model_text(audit_resp)))
    approved = bool(audit_json.get('approved', False))
    confidence = str(audit_json.get('confidence') or 'low').strip().lower()
    corrections = [str(c).strip() for c in (audit_json.get('corrections') or []) if str(c).strip()]
    warnings = [str(w).strip() for w in (audit_json.get('warnings') or []) if str(w).strip()]

    if not approved or confidence == 'low':
        reason = '; '.join(warnings or corrections) or 'confidence low or rejected by fact-check pass'
        raise RuntimeError(f'Fact-check audit rejected draft ({confidence}): {reason}')

    revised = audit_json.get('revisedArticle')
    if not isinstance(revised, dict) or not revised.get('title') or not revised.get('paragraphs'):
        raise RuntimeError('Fact-check audit returned an invalid revisedArticle payload.')

    audit_info = {
        'auditModelUsed': audit_model,
        'confidence': confidence,
        'corrections': corrections,
        'warnings': warnings,
        'slopFlagsDetected': detected_slop,
    }
    return (sanitize_value(revised), audit_info)


def polish_fiction_slop(
    api_key: str,
    model_used: str,
    model_chain: list[str],
    draft_payload: dict,
    slop_flags: list[str],
    current_date: str,
) -> tuple[dict, str | None]:
    """Conditionally rewrite LLM clichés in fiction drafts. Falls back safely to the original
    draft if optional polish hits a temporary quota error.
    """
    if not slop_flags:
        return (draft_payload, None)
    flag_lines = '\n'.join(f'- {item}' for item in slop_flags)
    draft_json = json.dumps(draft_payload, indent=2, ensure_ascii=False)
    prompt = (
        f'Anda adalah editor sastra Indonesia (gaya cerpen Koran Kompas) untuk khoharrohman.my.id. Tanggal: {current_date}.\n\n'
        f'Draf fiksi berikut mengandung pola AI slop yang harus dibersihkan:\n{flag_lines}\n\n'
        f'Draf saat ini:\n{draft_json}\n\n'
        'Tugas penyuntingan:\n'
        '1. Hapus atau tulis ulang setiap frasa/judul/ringkasan yang ditandai di atas menjadi prosa fiksi yang kering, wajar, dan manusiawi.\n'
        '2. Pertahankan alur, tokoh, latar budaya, dan keselarasan dwibahasa (Indonesia + Inggris).\n'
        '3. Pastikan panjang paragraf bervariasi alami dan dialog tidak menggurui.\n'
        '4. DILARANG memakai tanda em-dash atau en-dash, dan biarkan "sources": [].\n\n'
        'Keluarkan HANYA 1 objek JSON valid dengan skema yang persis sama seperti draf di atas.'
    )
    ordered_chain = [model_used] + [m for m in model_chain if m != model_used]
    try:
        resp, polish_model = call_gemini_with_fallback(
            api_key=api_key,
            model_chain=ordered_chain,
            prompt=prompt,
            kind='fiksi',
            temperature=0.55,
            require_grounding=False,
        )
        polished = sanitize_value(extract_json_object(extract_model_text(resp)))
        if isinstance(polished, dict) and polished.get('title') and polished.get('paragraphs'):
            return (polished, polish_model)
    except Exception as exc:
        print(f'Optional fiction anti-slop polish skipped ({type(exc).__name__}); keeping original draft.', file=sys.stderr)
    return (draft_payload, None)


def build_revision_prompt(
    existing_article: dict,
    revision_notes: str,
    current_date: str,
    grounded_evidence: str = '',
) -> str:
    article_json = json.dumps(existing_article, indent=2, ensure_ascii=False)
    kind = existing_article.get('kind', 'nonfiksi')
    evidence_section = ''
    if kind == 'nonfiksi':
        anti_slop_rule = (
            'Gaya anti-AI-slop: tulis seperti esais cetak Indonesia yang tajam, bukan ringkasan Wikipedia. '
            'Hindari judul template "X: Dari Y hingga Z", pembuka "X, atau Y dalam bahasa Z, adalah...", '
            'ringkasan "Menelusuri..."/"Artikel ini...", pola "Bukan sekadar X, melainkan Y", '
            'transisi "Secara keseluruhan,"/"Untuk memahami...", dan klise Inggris (delve, tapestry, testament, pivotal, underscores).'
        )
        if grounded_evidence.strip():
            grounding_rule = (
                'WAJIB hanya menuliskan fakta, nomor UU/pasal, nomor putusan, tanggal, dan nama tokoh yang tercantum dalam '
                'BAHAN REFERENSI TERVERIFIKASI di bawah. Jangan menambahkan URL palsu ke `sources`.'
            )
            evidence_section = f'\n\nBAHAN REFERENSI TERVERIFIKASI:\n{grounded_evidence.strip()}\n'
        else:
            grounding_rule = (
                'WAJIB hanya menuliskan fakta, nomor UU/pasal, nomor putusan, tanggal, dan nama tokoh yang terverifikasi '
                'melalui pencarian Google Search dan sumber resmi. Jangan menambahkan URL palsu ke `sources`.'
            )
    else:
        anti_slop_rule = (
            'Gaya anti-AI-slop fiksi: pertahankan prosa kering, tertahan, dan manusiawi. '
            'Hapus klise LLM seperti "menghela napas panjang", "rahangnya mengeras", "menelan ludah", '
            '"tersenyum tipis yang nyaris...", "hening menyelimuti", "berhadapan dengan luka lama", dan "Bukan karena X, melainkan Y".'
        )
        grounding_rule = 'Pertahankan sebagai karya fiksi sastra imajinatif berlatar Jawa/Sunda dan biarkan `sources` kosong ([]).'

    return (
        f'Anda adalah editor dan penulis utama untuk laman resmi khoharrohman.my.id. Tanggal: {current_date}.\n\n'
        f'Berikut draf artikel saat ini yang diminta untuk direvisi oleh penulis:\n{article_json}'
        f'{evidence_section}\n\n'
        f'CATATAN REVISI DARI PENULIS (WAJIB diikuti dengan tepat):\n"{revision_notes.strip()}"\n\n'
        f'Aturan revisi wajib:\n'
        f'1. Terapkan semua arahan revisi penulis secara menyeluruh sambil menjaga keselarasan dwibahasa (Bahasa Indonesia + Bahasa Inggris).\n'
        f'2. {grounding_rule}\n'
        f'3. {anti_slop_rule}\n'
        f'4. Pertahankan nilai `slug`, `kind`, dan `category` yang sama.\n'
        f'5. DILARANG memakai tanda em-dash atau en-dash di seluruh teks (gunakan koma, titik, titik dua, atau tanda hubung biasa "-").\n\n'
        'Keluarkan HANYA 1 objek JSON valid tanpa teks pengantar dan tanpa markdown fence tambahan, dengan skema persis sama seperti draf di atas.'
    )


def revise_article_with_report(
    api_key: str,
    model: str,
    existing_article: dict,
    revision_notes: str,
    root: Path = ROOT,
    current_date: date | None = None,
    min_sources: int = DEFAULT_MIN_SOURCES,
) -> tuple[dict, dict]:
    if not api_key or not api_key.strip():
        raise ValueError('GEMINI_API_KEY is required.')
    if not revision_notes or not revision_notes.strip():
        raise ValueError('Revision notes are required.')

    model_chain = build_model_chain(model)
    cur_date = current_date or today_wib_date()
    date_str = cur_date.isoformat()

    kind = str(existing_article.get('kind') or 'nonfiksi').strip().lower()
    if kind not in ('nonfiksi', 'fiksi'):
        raise ValueError("Existing draft 'kind' must be 'nonfiksi' or 'fiksi'.")
    category = str(existing_article.get('category') or ('Cerita Fiksi' if kind == 'fiksi' else 'Hukum Tata Negara')).strip()
    category_en = str(existing_article.get('categoryEn') or CATEGORY_TRANSLATIONS.get(category, '')).strip()
    slug = str(existing_article.get('slug') or '').strip()
    published_at = str(existing_article.get('publishedAt') or date_str).strip()

    grounding_mode = 'none_fiction'
    if kind == 'nonfiksi':
        prompt = build_revision_prompt(existing_article, revision_notes, date_str)
        try:
            stage1_resp, model_used = call_gemini_with_fallback(
                api_key=api_key,
                model_chain=model_chain,
                prompt=prompt,
                kind=kind,
                temperature=0.35,
                require_grounding=True,
            )
            grounding_mode = 'google_search'
            draft_raw = sanitize_value(extract_json_object(extract_model_text(stage1_resp)))
            combined_chunks = extract_raw_grounded_chunks(stage1_resp)
            for prev_src in (existing_article.get('sources') or []):
                if isinstance(prev_src, dict) and prev_src.get('label') and prev_src.get('url'):
                    combined_chunks.append({'label': str(prev_src['label']), 'url': str(prev_src['url'])})
            verified_sources = collect_verified_grounded_sources(combined_chunks, max_sources=6)
            if len(verified_sources) < min_sources:
                raise RuntimeError(
                    f'Strict grounding gate failed during revision: only {len(verified_sources)} live verified source(s) '
                    f'found (minimum required: {min_sources}).'
                )
            revised_article, audit_info = audit_nonfiksi_draft(
                api_key=api_key,
                model_used=model_used,
                model_chain=model_chain,
                draft_payload=draft_raw,
                verified_sources=verified_sources,
                current_date=date_str,
                require_grounding=True,
            )
        except RuntimeError:
            print(
                'Native Google Search grounding unavailable during revision; using live web source evidence fallback.',
                file=sys.stderr,
            )
            grounding_mode = 'live_web_sources'
            verified_sources, evidence_text = gather_revision_web_evidence(existing_article, min_sources=min_sources)
            fallback_prompt = build_revision_prompt(
                existing_article,
                revision_notes,
                date_str,
                grounded_evidence=evidence_text,
            )
            stage1_resp, model_used = call_gemini_with_fallback(
                api_key=api_key,
                model_chain=model_chain,
                prompt=fallback_prompt,
                kind=kind,
                temperature=0.35,
                require_grounding=False,
            )
            draft_raw = sanitize_value(extract_json_object(extract_model_text(stage1_resp)))
            revised_article, audit_info = audit_nonfiksi_draft(
                api_key=api_key,
                model_used=model_used,
                model_chain=model_chain,
                draft_payload=draft_raw,
                verified_sources=verified_sources,
                current_date=date_str,
                require_grounding=False,
                grounded_evidence=evidence_text,
            )
        article_raw = revised_article
        final_sources = verified_sources
    else:
        prompt = build_revision_prompt(existing_article, revision_notes, date_str)
        stage1_resp, model_used = call_gemini_with_fallback(
            api_key=api_key,
            model_chain=model_chain,
            prompt=prompt,
            kind=kind,
            temperature=0.75,
            require_grounding=False,
        )
        raw_fic = sanitize_value(extract_json_object(extract_model_text(stage1_resp)))
        fic_slop = detect_ai_slop(raw_fic)
        article_raw, polish_model = polish_fiction_slop(
            api_key=api_key,
            model_used=model_used,
            model_chain=model_chain,
            draft_payload=raw_fic,
            slop_flags=fic_slop,
            current_date=date_str,
        )
        final_sources = []
        audit_info = {
            'auditModelUsed': polish_model,
            'confidence': 'fiction',
            'corrections': [],
            'warnings': [],
            'slopFlagsDetected': fic_slop,
        }

    pub_mod = load_module('publish_from_payload', root / 'scripts' / 'publish-from-payload.py')
    raw_title = str(article_raw.get('title') or existing_article.get('title') or '').strip()
    if not raw_title:
        raise ValueError('Revised article is missing title.')

    fixed_slug = pub_mod.validate_slug(slug or article_raw.get('slug'), raw_title)
    payload: dict = {
        'slug': fixed_slug,
        'kind': kind,
        'category': category,
        'title': raw_title,
        'excerpt': str(article_raw.get('excerpt') or '').strip(),
        'publishedAt': published_at,
        'paragraphs': article_raw.get('paragraphs'),
        'upsert': True,
    }
    if category_en:
        payload['categoryEn'] = category_en
    if str(article_raw.get('titleEn') or '').strip():
        payload['titleEn'] = str(article_raw['titleEn']).strip()
    if str(article_raw.get('excerptEn') or '').strip():
        payload['excerptEn'] = str(article_raw['excerptEn']).strip()
    if final_sources:
        payload['sources'] = final_sources

    entry, _, _ = pub_mod.prepare_entry(payload, existing_item=existing_article)
    # Remove updatedAt on unpublished drafts if equal to publishedAt
    if entry.get('updatedAt') == entry.get('publishedAt'):
        entry.pop('updatedAt', None)
    clean_entry = sanitize_value(entry)

    report = sanitize_value({
        'slug': clean_entry['slug'],
        'kind': clean_entry['kind'],
        'category': clean_entry['category'],
        'title': clean_entry['title'],
        'titleEn': clean_entry.get('titleEn', ''),
        'excerpt': clean_entry['excerpt'],
        'modelUsed': model_used,
        'auditModelUsed': audit_info['auditModelUsed'],
        'groundingMode': grounding_mode,
        'confidence': audit_info['confidence'],
        'verifiedSources': final_sources,
        'corrections': audit_info['corrections'],
        'warnings': audit_info['warnings'],
        'slopFlagsDetected': audit_info.get('slopFlagsDetected', []),
        'slopFlagsRemaining': detect_ai_slop(clean_entry),
        'revisionNotesApplied': revision_notes.strip(),
    })
    return (clean_entry, report)


def generate_article_with_report(
    api_key: str,
    model: str = DEFAULT_MODEL,
    kind_arg: str = 'auto',
    category_arg: str = '',
    topic: str = '',
    root: Path = ROOT,
    current_date: date | None = None,
    min_sources: int = DEFAULT_MIN_SOURCES,
    queue_file: Path | None = None,
    slot_offset: int = 0,
) -> tuple[dict, dict]:
    if not api_key or not api_key.strip():
        raise ValueError('GEMINI_API_KEY is required.')

    model_chain = build_model_chain(model)
    cur_date = current_date or today_wib_date()
    date_str = cur_date.isoformat()
    kind, category, category_en = resolve_rubric(kind_arg, category_arg, cur_date, slot_offset=slot_offset)

    berita_path = root / 'berita.json'
    berita_data = json.loads(berita_path.read_text(encoding='utf-8')) if berita_path.exists() else {'items': []}
    existing_items = list(berita_data.get('items') or [])
    if queue_file and queue_file.exists():
        q_data = json.loads(queue_file.read_text(encoding='utf-8'))
        for draft in (q_data.get('drafts') or []):
            art = draft.get('article') if isinstance(draft, dict) else None
            if isinstance(art, dict) and art.get('title'):
                existing_items.insert(0, art)
    existing_slugs = {str(item.get('slug') or '') for item in existing_items}

    grounding_mode = 'none_fiction'
    if kind == 'nonfiksi':
        prompt = build_prompt(kind, category, category_en, topic, existing_items, date_str)
        try:
            stage1_resp, model_used = call_gemini_with_fallback(
                api_key=api_key,
                model_chain=model_chain,
                prompt=prompt,
                kind=kind,
                temperature=0.45,
                require_grounding=True,
            )
            grounding_mode = 'google_search'
            draft_raw = sanitize_value(extract_json_object(extract_model_text(stage1_resp)))
            raw_chunks = extract_raw_grounded_chunks(stage1_resp)
            verified_sources = collect_verified_grounded_sources(raw_chunks, max_sources=6)
            if len(verified_sources) < min_sources:
                raise RuntimeError(
                    f'Strict grounding gate failed: only {len(verified_sources)} live verified source(s) '
                    f'found (minimum required: {min_sources}). Refusing to generate unverified nonfiction article.'
                )
            revised_article, audit_info = audit_nonfiksi_draft(
                api_key=api_key,
                model_used=model_used,
                model_chain=model_chain,
                draft_payload=draft_raw,
                verified_sources=verified_sources,
                current_date=date_str,
                require_grounding=True,
            )
        except RuntimeError:
            print(
                'Native Google Search grounding unavailable (quota/API); switching to live RSS/Wikipedia grounding fallback.',
                file=sys.stderr,
            )
            grounding_mode = 'live_web_sources'
            verified_sources, evidence_text, topic_hint = gather_free_web_grounding(
                category=category,
                topic=topic,
                existing_items=existing_items,
                slot_offset=slot_offset,
                min_sources=min_sources,
            )
            fallback_prompt = build_prompt(
                kind,
                category,
                category_en,
                topic_hint,
                existing_items,
                date_str,
                grounded_evidence=evidence_text,
            )
            stage1_resp, model_used = call_gemini_with_fallback(
                api_key=api_key,
                model_chain=model_chain,
                prompt=fallback_prompt,
                kind=kind,
                temperature=0.4,
                require_grounding=False,
            )
            draft_raw = sanitize_value(extract_json_object(extract_model_text(stage1_resp)))
            revised_article, audit_info = audit_nonfiksi_draft(
                api_key=api_key,
                model_used=model_used,
                model_chain=model_chain,
                draft_payload=draft_raw,
                verified_sources=verified_sources,
                current_date=date_str,
                require_grounding=False,
                grounded_evidence=evidence_text,
            )
        article_raw = revised_article
        final_sources = verified_sources
    else:
        prompt = build_prompt(kind, category, category_en, topic, existing_items, date_str)
        stage1_resp, model_used = call_gemini_with_fallback(
            api_key=api_key,
            model_chain=model_chain,
            prompt=prompt,
            kind=kind,
            temperature=0.85,
            require_grounding=False,
        )
        raw_fic = sanitize_value(extract_json_object(extract_model_text(stage1_resp)))
        fic_slop = detect_ai_slop(raw_fic)
        article_raw, polish_model = polish_fiction_slop(
            api_key=api_key,
            model_used=model_used,
            model_chain=model_chain,
            draft_payload=raw_fic,
            slop_flags=fic_slop,
            current_date=date_str,
        )
        final_sources = []
        audit_info = {
            'auditModelUsed': polish_model,
            'confidence': 'fiction',
            'corrections': [],
            'warnings': [],
            'slopFlagsDetected': fic_slop,
        }

    pub_mod = load_module('publish_from_payload', root / 'scripts' / 'publish-from-payload.py')
    raw_title = str(article_raw.get('title') or '').strip()
    if not raw_title:
        raise ValueError('Generated article is missing title.')

    base_slug = pub_mod.validate_slug(article_raw.get('slug'), raw_title)
    unique_slug = ensure_unique_slug(base_slug, existing_slugs, date_str)

    payload: dict = {
        'slug': unique_slug,
        'kind': kind,
        'category': category,
        'title': raw_title,
        'excerpt': str(article_raw.get('excerpt') or '').strip(),
        'publishedAt': date_str,
        'paragraphs': article_raw.get('paragraphs'),
        'upsert': False,
    }

    resolved_cat_en = category_en or str(article_raw.get('categoryEn') or '').strip()
    if resolved_cat_en:
        payload['categoryEn'] = resolved_cat_en
    if str(article_raw.get('titleEn') or '').strip():
        payload['titleEn'] = str(article_raw['titleEn']).strip()
    if str(article_raw.get('excerptEn') or '').strip():
        payload['excerptEn'] = str(article_raw['excerptEn']).strip()
    if final_sources:
        payload['sources'] = final_sources

    entry, _, _ = pub_mod.prepare_entry(payload, existing_item=None)
    clean_entry = sanitize_value(entry)

    report = sanitize_value({
        'slug': clean_entry['slug'],
        'kind': clean_entry['kind'],
        'category': clean_entry['category'],
        'title': clean_entry['title'],
        'titleEn': clean_entry.get('titleEn', ''),
        'excerpt': clean_entry['excerpt'],
        'modelUsed': model_used,
        'auditModelUsed': audit_info['auditModelUsed'],
        'groundingMode': grounding_mode,
        'confidence': audit_info['confidence'],
        'verifiedSources': final_sources,
        'corrections': audit_info['corrections'],
        'warnings': audit_info['warnings'],
        'slopFlagsDetected': audit_info.get('slopFlagsDetected', []),
        'slopFlagsRemaining': detect_ai_slop(clean_entry),
    })
    return (clean_entry, report)


def generate_article(
    api_key: str,
    model: str = DEFAULT_MODEL,
    kind_arg: str = 'auto',
    category_arg: str = '',
    topic: str = '',
    root: Path = ROOT,
    current_date: date | None = None,
    min_sources: int = DEFAULT_MIN_SOURCES,
) -> dict:
    entry, _ = generate_article_with_report(
        api_key=api_key,
        model=model,
        kind_arg=kind_arg,
        category_arg=category_arg,
        topic=topic,
        root=root,
        current_date=current_date,
        min_sources=min_sources,
    )
    return entry


def publish_via_api(entry: dict, api_url: str, article_api_key: str) -> dict:
    if not article_api_key or not article_api_key.strip():
        raise ValueError('ARTICLE_API_KEY is required when using --via-api.')
    headers = {
        'Content-Type': 'application/json',
        'X-API-Key': article_api_key.strip(),
        'User-Agent': 'khoharrohman-auto-generator',
    }
    return _post_json(api_url, entry, headers, timeout=60)


def publish_locally(entry: dict, root: Path) -> None:
    berita_path = root / 'berita.json'
    data = json.loads(berita_path.read_text(encoding='utf-8'))
    items = data.setdefault('items', [])
    if any(item.get('slug') == entry['slug'] for item in items):
        raise ValueError(f"Slug '{entry['slug']}' already exists in berita.json.")
    items.insert(0, entry)
    data['updatedAt'] = today_wib()
    berita_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    build_mod = load_module('build_news', root / 'scripts' / 'build-news.py')
    build_mod.build(root)


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Generate and verify a bilingual article using Carbon/Neon/Helium/Hydrogen Gemini models.'
    )
    parser.add_argument('--kind', default=os.environ.get('INPUT_KIND') or 'auto', choices=['auto', 'nonfiksi', 'fiksi'])
    parser.add_argument('--category', default=os.environ.get('INPUT_CATEGORY') or '')
    parser.add_argument('--topic', default=os.environ.get('INPUT_TOPIC') or '')
    parser.add_argument('--model', default=os.environ.get('GEMINI_MODEL') or DEFAULT_MODEL)
    parser.add_argument('--min-sources', type=int, default=DEFAULT_MIN_SOURCES)
    parser.add_argument('--queue-file', type=Path, default=None, help='Include queued draft titles/slugs for anti-duplicate checks')
    parser.add_argument('--slot-offset', type=int, default=0, help='Offset for auto rubric rotation during batch stock creation')
    parser.add_argument('--report-file', type=Path, default=None, help='Write JSON audit report to this path')
    parser.add_argument('--output-json', type=Path, default=None, help='Write {article, report} JSON to this path without updating berita.json')
    parser.add_argument('--revise-from', type=Path, default=None, help='Path to existing article JSON to revise')
    parser.add_argument('--revision-notes', default=os.environ.get('INPUT_REVISION_NOTES') or '', help='Revision notes when using --revise-from')
    parser.add_argument('--dry-run', action='store_true', help='Validate and print generated JSON without saving or publishing')
    parser.add_argument('--via-api', action='store_true', help='Send generated article to POST /api/publish instead of writing locally')
    args = parser.parse_args()

    try:
        api_key = os.environ.get('GEMINI_API_KEY', '').strip()
        if not api_key:
            raise ValueError('GEMINI_API_KEY environment variable is not set.')

        if args.revise_from is not None:
            existing_data = json.loads(args.revise_from.read_text(encoding='utf-8'))
            existing_article = existing_data.get('article') if isinstance(existing_data, dict) and 'article' in existing_data else existing_data
            entry, report = revise_article_with_report(
                api_key=api_key,
                model=args.model,
                existing_article=existing_article,
                revision_notes=args.revision_notes,
                root=ROOT,
                min_sources=args.min_sources,
            )
        else:
            entry, report = generate_article_with_report(
                api_key=api_key,
                model=args.model,
                kind_arg=args.kind,
                category_arg=args.category,
                topic=args.topic,
                root=ROOT,
                min_sources=args.min_sources,
                queue_file=args.queue_file,
                slot_offset=args.slot_offset,
            )

        if args.report_file:
            args.report_file.parent.mkdir(parents=True, exist_ok=True)
            args.report_file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

        if args.output_json:
            args.output_json.parent.mkdir(parents=True, exist_ok=True)
            args.output_json.write_text(
                json.dumps({'article': entry, 'report': report}, indent=2, ensure_ascii=False) + '\n',
                encoding='utf-8',
            )
            print(f"Wrote draft '{entry['slug']}' ({report['modelUsed']}, confidence={report['confidence']}) -> {args.output_json}")
            return 0

        if args.dry_run:
            print(json.dumps({'article': entry, 'report': report}, indent=2, ensure_ascii=False))
            return 0

        if args.via_api:
            api_url = os.environ.get('PUBLISH_API_URL', DEFAULT_API_URL).strip() or DEFAULT_API_URL
            article_key = os.environ.get('ARTICLE_API_KEY', '').strip()
            result = publish_via_api(entry, api_url, article_key)
            print(f"Queued via API ({report['modelUsed']}): {entry['slug']} -> {result.get('articleUrl', api_url)}")
            return 0

        publish_locally(entry, ROOT)
        print(
            f"Built '{entry['title']}' ({report['modelUsed']}, confidence={report['confidence']}) "
            f"-> artikel/{entry['slug']}.html"
        )
        return 0
    except Exception as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
