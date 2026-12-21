"""Build standalone /artikel/ page and article detail pages (Nonfiksi & Fiksi) from berita.json.

Schema for berita.json:
{
  "updatedAt": "YYYY-MM-DD",
  "items": [
    {
      "slug": "judul-tulisan",
      "kind": "nonfiksi",                       # "nonfiksi" (HTN, sejarah Jawa, berita) or "fiksi" (cerita rekaan)
      "category": "Hukum Tata Negara",          # e.g. "Hukum Tata Negara", "Sejarah & Budaya Jawa", "Cerita Fiksi"
      "categoryEn": "Constitutional Law",       # optional English category label
      "title": "Judul Berita, Kajian, atau Cerita",
      "titleEn": "Optional English Title",      # optional English headline
      "publishedAt": "YYYY-MM-DD",
      "updatedAt": "YYYY-MM-DD",                # optional
      "excerpt": "Ringkasan singkat 1-2 kalimat.",
      "excerptEn": "Optional English summary.", # optional English summary/lead
      "image": "artikel/images/sampul.webp",    # optional local image
      "imageAlt": "Deskripsi singkat gambar",   # required when "image" is set
      "imageAltEn": "Short image description",  # optional English alt text
      "imageCaption": "Keterangan foto",        # optional
      "imageCaptionEn": "Photo caption",        # optional English caption
      "sources": [                              # optional (recommended for nonfiksi)
        {
          "label": "Putusan MK / Arsip Sejarah",
          "labelEn": "Constitutional Court Decision / Historical Archive",
          "url": "https://..."
        }
      ],
      "paragraphs": [
        "Paragraf teks biasa...",
        { "type": "paragraph", "text": "Paragraf ID...", "textEn": "Paragraph EN..." },
        { "type": "heading", "text": "Subjudul Opsional", "textEn": "Optional Subheading" },
        {
          "type": "image",
          "src": "artikel/images/ilustrasi-1.webp",
          "alt": "Deskripsi ilustrasi",
          "altEn": "Illustration description",
          "caption": "Keterangan ilustrasi (opsional)",
          "captionEn": "Optional illustration caption"
        }
      ],
      "paragraphsEn": [                         # optional parallel English blocks matching paragraphs
        "Plain English paragraph..."
      ]
    }
  ]
}
"""
from datetime import date
import html
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ARTIKEL_DIR = ROOT / 'artikel'
SITE_URL = 'https://khoharrohman.my.id'
AUTHOR_NAME = 'Khohar Muhamad Fatahurrohman'
HOME_CSS_VERSION = '11'
CSS_VERSION = '5'

months = [
    'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
    'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember',
]

months_en = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
]

CATEGORY_TRANSLATIONS = {
    'Hukum Tata Negara': 'Constitutional Law',
    'Sejarah & Budaya Jawa': 'Javanese Cultural History',
    'Cerita Fiksi': 'Short Fiction',
}


def esc(value):
    return html.escape(str(value), quote=True)


def formatted(value):
    day = date.fromisoformat(value)
    return f'{day.day} {months[day.month - 1]} {day.year}'


def formatted_en(value):
    day = date.fromisoformat(value)
    return f'{months_en[day.month - 1]} {day.day}, {day.year}'


def render_time(value):
    id_text = formatted(value)
    en_text = formatted_en(value)
    return (
        f'<time datetime="{esc(value)}" data-language-text '
        f'data-id="{esc(id_text)}" data-en="{esc(en_text)}">{esc(id_text)}</time>'
    )


def lang_attrs(id_text, en_text=None):
    if en_text and str(en_text).strip():
        return f' data-language-text data-id="{esc(id_text)}" data-en="{esc(en_text)}"'
    return ''


def alt_attrs(id_alt, en_alt=None):
    base = f'alt="{esc(id_alt)}"'
    if en_alt and str(en_alt).strip():
        return f'{base} data-alt-id="{esc(id_alt)}" data-alt-en="{esc(en_alt)}"'
    return base


def infer_kind(item):
    raw_kind = str(item.get('kind', '')).strip().lower()
    if raw_kind in ('nonfiksi', 'fiksi'):
        return raw_kind
    cat = str(item.get('category', '')).strip().lower()
    if 'fiksi' in cat and 'nonfiksi' not in cat:
        return 'fiksi'
    return 'nonfiksi'


def validate_local_image(root, rel_path):
    assert isinstance(rel_path, str) and rel_path.strip(), 'Image path must be a non-empty string'
    normalized = rel_path.replace('\\', '/').strip()
    assert not normalized.startswith(('http://', 'https://', '/', 'data:', 'javascript:')), (
        f'Image path must be a local relative path inside the repository: {rel_path}'
    )
    parts = Path(normalized).parts
    assert '..' not in parts, f'Image path cannot traverse parent directories: {rel_path}'
    full_path = (root / normalized).resolve()
    assert full_path.is_file(), f'Image file not found: {normalized}'
    return normalized


def image_href(rel_path, in_artikel_dir=False):
    if not in_artikel_dir:
        return rel_path
    if rel_path.startswith('artikel/'):
        return rel_path[len('artikel/'):]
    return '../' + rel_path


def render_kind_label(kind):
    if kind == 'fiksi':
        return '<span class="rubric-tag is-fiksi" data-id="Fiksi" data-en="Fiction">Fiksi</span>'
    return '<span class="rubric-tag is-nonfiksi" data-id="Nonfiksi" data-en="Nonfiction">Nonfiksi</span>'


def render_entries(entry_items, prefix, in_artikel_dir=False):
    cards = []
    for item in entry_items:
        kind = item['kind']
        has_img = bool(item.get('image'))
        cls = 'news-item has-thumb' if has_img else 'news-item'
        href = f'{prefix}{esc(item["slug"])}.html'
        title_en = item.get('titleEn')
        cat_en = item.get('categoryEn') or CATEGORY_TRANSLATIONS.get(item['category'])
        excerpt_en = item.get('excerptEn')
        alt_en = item.get('imageAltEn')
        thumb = ''
        if has_img:
            src = image_href(item['image'], in_artikel_dir=in_artikel_dir)
            thumb = (
                f'\n  <a class="news-thumb" href="{href}">'
                f'<img src="{esc(src)}" {alt_attrs(item["imageAlt"], alt_en)} loading="lazy" decoding="async"></a>'
            )
        tag = render_kind_label(kind)
        kind_en = 'fiction' if kind == 'fiksi' else 'nonfiction'
        search_parts = [
            item['title'],
            title_en or '',
            item['category'],
            cat_en or '',
            item['excerpt'],
            excerpt_en or '',
            kind,
            kind_en,
        ]
        search_blob = esc(' '.join(p for p in search_parts if p).lower())
        lang_tag = '' if (title_en or excerpt_en) else ' lang="id"'
        cards.append(
            f'''<article class="{cls}" data-kind="{esc(kind)}" data-search="{search_blob}"{lang_tag}>
  <div class="news-date"><div class="news-badges">{tag}</div>{render_time(item['publishedAt'])}<span class="news-category"{lang_attrs(item['category'], cat_en)}>{esc(item['category'])}</span></div>
  <div><h3 class="news-title"><a href="{href}"{lang_attrs(item['title'], title_en)}>{esc(item['title'])}</a></h3>
    <p class="news-excerpt"{lang_attrs(item['excerpt'], excerpt_en)}>{esc(item['excerpt'])}</p>
  </div>{thumb}
</article>'''
        )
    return '\n'.join(cards)


def render_body_blocks(blocks):
    rendered = []
    for block in blocks:
        if isinstance(block, str):
            rendered.append(f'<p>{esc(block)}</p>')
        elif block['type'] == 'paragraph':
            text_id = block['text']
            text_en = block.get('textEn')
            rendered.append(f'<p{lang_attrs(text_id, text_en)}>{esc(text_id)}</p>')
        elif block['type'] == 'heading':
            text_id = block['text']
            text_en = block.get('textEn')
            rendered.append(f'<h2{lang_attrs(text_id, text_en)}>{esc(text_id)}</h2>')
        elif block['type'] == 'image':
            src = image_href(block['src'], in_artikel_dir=True)
            caption_id = block.get('caption')
            caption_en = block.get('captionEn')
            caption = (
                f'<figcaption{lang_attrs(caption_id, caption_en)}>{esc(caption_id)}</figcaption>'
                if caption_id
                else ''
            )
            rendered.append(
                f'<figure class="article-figure">'
                f'<img src="{esc(src)}" {alt_attrs(block["alt"], block.get("altEn"))} loading="lazy" decoding="async">'
                f'{caption}</figure>'
            )
    return ''.join(rendered)


def render_sources(sources):
    if not sources:
        return ''
    lis = []
    for src in sources:
        raw_label = src['label']
        raw_label_en = src.get('labelEn')
        label_html = (
            f'<span{lang_attrs(raw_label, raw_label_en)}>{esc(raw_label)}</span>'
            if raw_label_en
            else esc(raw_label)
        )
        url = src.get('url')
        if url:
            lis.append(f'<li><a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{label_html} &#8599;</a></li>')
        else:
            lis.append(f'<li>{label_html}</li>')
    return (
        '<aside class="article-sources" aria-label="Rujukan" data-aria-id="Rujukan" data-aria-en="References">'
        '<h2 data-id="Rujukan &amp; Sumber" data-en="References &amp; Sources">Rujukan &amp; Sumber</h2>'
        f'<ul>{"".join(lis)}</ul></aside>'
    )


ARCHIVE_TRANSLATIONS = {
    'Artikel': 'Articles',
    'Artikel | Khohar Rohman': 'Articles | Khohar Rohman',
    'Halaman khusus artikel Khohar Muhamad Fatahurrohman: tulisan nonfiksi sosial humaniora (sejarah, budaya, hukum, dan isu sosial) serta cerita fiksi berlatar Pulau Jawa.': 'Dedicated articles page by Khohar Muhamad Fatahurrohman: nonfiction in the social sciences and humanities (history, culture, law, and social issues), alongside fiction set in Java.',
    'Seluruh tulisan dikelompokkan ke dalam dua rubrik, yaitu Nonfiksi (sosial humaniora: sejarah, budaya, hukum, dan isu sosial kemasyarakatan) dan Fiksi (cerita rekaan berlatar tradisi Jawa dan Sunda), agar konteks setiap tulisan jelas bagi pembaca.': 'All entries are organized into two rubrics, Nonfiction (social sciences and humanities: history, culture, law, and public affairs) and Fiction (imaginative stories rooted in Javanese and Sundanese traditions), so readers immediately know the context of every piece.',
    'Nonfiksi · Sosial Humaniora': 'Nonfiction · Social Humanities',
    'Tulisan faktual seputar sosial humaniora yang mencakup sejarah dan budaya Pulau Jawa, tinjauan hukum serta kebijakan publik, dan isu kemasyarakatan.': 'Factual writing in the social sciences and humanities covering Javanese history and culture, commentary on law and public policy, and social issues.',
    'Fiksi · Jawa & Sunda': 'Fiction · Java & Sunda',
    'Cerita pendek, fragmen naratif, dan karya rekaan imajinatif berlatar Pulau Jawa (terutama tradisi suku Jawa dan Sunda) yang dipisahkan dari tulisan faktual.': 'Short stories, narrative fragments, and imaginative fiction set in Java (centered on Javanese and Sundanese traditions), clearly separated from factual reporting.',
    'Daftar Artikel': 'Article Index',
    'Belum ada artikel yang diterbitkan.': 'No articles have been published yet.',
    'Artikel harian pada rubrik Nonfiksi maupun Fiksi akan ditampilkan di halaman khusus ini setelah diterbitkan.': 'Daily articles across Nonfiction and Fiction rubrics will appear on this dedicated page once published.',
    'Beranda': 'Home',
    'Buku': 'Books',
    'Profil': 'Profile',
    'Kontak': 'Contact',
    'Langsung ke isi': 'Skip to content',
    '← Semua artikel': '← All articles',
    'Copyright © 2026 Khohar Muhamad Fatahurrohman. Hak cipta dilindungi.': 'Copyright © 2026 Khohar Muhamad Fatahurrohman. All rights reserved.',
    'Semua': 'All',
    'Nonfiksi': 'Nonfiction',
    'Fiksi': 'Fiction',
    'Tidak ada artikel yang cocok dengan filter ini.': 'No articles match this filter.',
}


def translate_archive_markup(source):
    def leaf(match):
        opening, text, closing = match.groups()
        value = html.unescape(text).strip()
        if value in ARCHIVE_TRANSLATIONS and 'data-id=' not in opening:
            opening = opening[:-1] + f' data-id="{esc(value)}" data-en="{esc(ARCHIVE_TRANSLATIONS[value])}">'
        return opening + text + closing

    source = re.sub(r'(<(?:h1|h2|h3|p|span|a|button|title)\b[^>]*>)([^<>]+)(</(?:h1|h2|h3|p|span|a|button|title)>)', leaf, source)

    def meta(match):
        tag = match.group(0)
        content = re.search(r'(?<![\w-])content="([^"]*)"', tag)
        if content:
            value = html.unescape(content.group(1))
            en = ARCHIVE_TRANSLATIONS.get(value)
            if not en and value.endswith(' | Khohar Rohman'):
                title = value.removesuffix(' | Khohar Rohman')
                if title in ARCHIVE_TRANSLATIONS:
                    en = ARCHIVE_TRANSLATIONS[title] + ' | Khohar Rohman'
            if en and 'data-content-id=' not in tag:
                tag = tag[:-1] + f' data-content-id="{esc(value)}" data-content-en="{esc(en)}">'
        return tag

    return re.sub(r'<meta\b[^>]*>', meta, source)


def shell(
    title,
    description,
    canonical,
    content,
    robots='index,follow',
    schema=None,
    og_image=None,
    og_type='website',
    extra_script='',
    title_en=None,
    description_en=None,
):
    structured = (
        '<script type="application/ld+json">'
        + json.dumps(schema, ensure_ascii=False).replace('<', '\\u003c')
        + '</script>'
        if schema
        else ''
    )
    canonical_url = f'{SITE_URL}/{canonical}'
    full_title_id = f'{title} | Khohar Rohman'
    full_title_en = f'{title_en} | Khohar Rohman' if title_en else None
    og_title_extra = (
        f' data-content-id="{esc(full_title_id)}" data-content-en="{esc(full_title_en)}"'
        if full_title_en
        else ''
    )
    desc_extra = (
        f' data-content-id="{esc(description)}" data-content-en="{esc(description_en)}"'
        if description_en
        else ''
    )
    social_meta = (
        f'<meta property="og:type" content="{esc(og_type)}">'
        f'<meta property="og:title" content="{esc(full_title_id)}"{og_title_extra}>'
        f'<meta property="og:description" content="{esc(description)}"{desc_extra}>'
        f'<meta property="og:url" content="{esc(canonical_url)}">'
    )
    resolved_og = og_image or 'og-card.jpg'
    image_url = f'{SITE_URL}/{resolved_og}'
    social_meta += (
        f'<meta property="og:image" content="{esc(image_url)}">'
        '<meta name="twitter:card" content="summary_large_image">'
        f'<meta name="twitter:image" content="{esc(image_url)}">'
    )

    header_html = (
        '<header class="site-header">'
        '<div class="shell header-inner">'
        '<a href="../" class="wordmark">'
        '<span class="wordmark-name notranslate">Khohar Rohman</span>'
        '<span class="wordmark-loc">Ngawi, ID</span>'
        '</a>'
        '<nav class="primary-nav" aria-label="Navigasi Utama" data-aria-id="Navigasi Utama" data-aria-en="Primary Navigation">'
        '<a href="../" class="nav-link">Beranda</a>'
        '<a href="../#literary" class="nav-link">Buku</a>'
        '<a href="./" class="nav-link is-active">Artikel</a>'
        '<a href="../#profil" class="nav-link">Profil</a>'
        '<a href="../#kontak" class="nav-link">Kontak</a>'
        '</nav>'
        '<div class="header-tools">'
        '<button type="button" class="icon-tool" aria-label="Ganti tema tampilan" data-aria-id="Ganti tema tampilan" data-aria-en="Toggle color theme" '
        'onclick="(function(){var d=document.documentElement,n=d.getAttribute(\'data-theme\')===\'dark\'?\'light\':\'dark\';'
        'd.setAttribute(\'data-theme\',n);try{localStorage.setItem(\'siteTheme\',n)}catch(e){}})()">'
        '<svg class="icon-sun" viewBox="0 0 20 20" fill="none" aria-hidden="true"><circle cx="10" cy="10" r="3.6" stroke="currentColor" stroke-width="1.6"/>'
        '<path d="M10 2.5V4.3M10 15.7V17.5M17.5 10H15.7M4.3 10H2.5M15.3 4.7L14 6M6 14L4.7 15.3M15.3 15.3L14 14M6 6L4.7 4.7" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>'
        '<svg class="icon-moon" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M15.8 12.4A6.5 6.5 0 0 1 7.6 4.2a6.5 6.5 0 1 0 8.2 8.2Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>'
        '</button>'
        '<button id="lang-toggle" class="text-tool" type="button"><span id="lang-text">ID / EN</span></button>'
        '<button type="button" class="icon-tool menu-btn" id="art-menu-btn" aria-expanded="false" aria-controls="art-mobile-nav" aria-label="Buka menu" data-aria-id="Buka menu" data-aria-en="Open menu">'
        '<svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M3 6H17M3 10H17M3 14H17" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>'
        '</button>'
        '</div>'
        '</div>'
        '<nav class="mobile-drawer" id="art-mobile-nav" hidden>'
        '<a href="../">Beranda</a>'
        '<a href="../#literary">Buku</a>'
        '<a href="./">Artikel</a>'
        '<a href="../#profil">Profil</a>'
        '<a href="../#kontak">Kontak</a>'
        '</nav>'
        '</header>'
    )

    footer_html = (
        '<footer class="site-footer">'
        '<div class="shell footer-inner">'
        '<div class="footer-left">'
        f'<span class="footer-copy">Copyright &copy; 2026 {AUTHOR_NAME}. Hak cipta dilindungi.</span>'
        '</div>'
        '<div class="footer-right">'
        '<a href="../">Beranda</a>'
        '<a href="../#literary">Buku</a>'
        '<a href="../#kontak">Kontak</a>'
        '</div>'
        '</div>'
        '</footer>'
    )

    menu_js = (
        '<script>'
        '(() => {'
        'const b = document.getElementById("art-menu-btn");'
        'const m = document.getElementById("art-mobile-nav");'
        'if (b && m) b.addEventListener("click", () => { const o = b.getAttribute("aria-expanded") === "true"; b.setAttribute("aria-expanded", String(!o)); m.hidden = o; });'
        '})();'
        '</script>'
    )

    title_tag = (
        f'<title{lang_attrs(full_title_id, full_title_en)}>{esc(full_title_id)}</title>'
        if full_title_en
        else f'<title>{esc(full_title_id)}</title>'
    )

    return translate_archive_markup(
        '<!DOCTYPE html>\n'
        '<html lang="id" data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f'{title_tag}'
        f'<meta name="description" content="{esc(description)}"{desc_extra}>'
        f'<meta name="robots" content="{esc(robots)}">\n'
        '<script>(function(){try{var s=localStorage.getItem("siteTheme");if(s==="dark"||s==="light")document.documentElement.setAttribute("data-theme",s);else if(window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").matches)document.documentElement.setAttribute("data-theme","dark")}catch(e){}})()</script>\n'
        f'<link rel="canonical" href="{esc(canonical_url)}">'
        f'{social_meta}\n'
        '<link rel="icon" href="../favicon.png" type="image/png">\n'
        '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link href="https://fonts.googleapis.com/css2?family=Literata:ital,opsz,wght@0,7..72,400;0,7..72,600;1,7..72,400&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">\n'
        f'<link rel="stylesheet" href="../home.css?v={HOME_CSS_VERSION}"><link rel="stylesheet" href="../artikel.css?v={CSS_VERSION}">{structured}\n'
        '<script defer src="../language.js?v=1"></script></head><body class="news-page"><a class="skip-link" href="#content">Langsung ke isi</a>\n'
        f'{header_html}\n'
        f'{content}\n'
        f'{footer_html}{menu_js}{extra_script}</body></html>\n'
    )


RUBRIC_CARDS_HTML = (
    '<div class="rubric-grid">'
    '<div class="rubric-card" data-pick-rubrik="nonfiksi">'
    '<span class="portal-kicker" data-id="Rubrik Nonfiksi" data-en="Nonfiction Rubric">Rubrik Nonfiksi</span>'
    '<h2>Nonfiksi &middot; Sosial Humaniora</h2>'
    '<p>Tulisan faktual seputar sosial humaniora yang mencakup sejarah dan budaya Pulau Jawa, tinjauan hukum serta kebijakan publik, dan isu kemasyarakatan.</p>'
    '</div>'
    '<div class="rubric-card" data-pick-rubrik="fiksi">'
    '<span class="portal-kicker" data-id="Rubrik Fiksi" data-en="Fiction Rubric">Rubrik Fiksi</span>'
    '<h2>Fiksi &middot; Jawa &amp; Sunda</h2>'
    '<p>Cerita pendek, fragmen naratif, dan karya rekaan imajinatif berlatar Pulau Jawa (terutama tradisi suku Jawa dan Sunda) yang dipisahkan dari tulisan faktual.</p>'
    '</div>'
    '</div>'
)

ARCHIVE_FILTER_SCRIPT = (
    '<script>'
    '(() => {'
    'const btns = Array.from(document.querySelectorAll("[data-desk-filter]"));'
    'const cards = Array.from(document.querySelectorAll(".news-item[data-kind]"));'
    'const input = document.getElementById("article-search-input");'
    'const empty = document.getElementById("archive-filter-empty");'
    'let activeKind = new URLSearchParams(location.search).get("rubrik") || "all";'
    'if (!["all", "nonfiksi", "fiksi"].includes(activeKind)) activeKind = "all";'
    'function apply() {'
    'const q = (input ? input.value : "").trim().toLowerCase();'
    'btns.forEach((b) => { const on = b.dataset.deskFilter === activeKind; b.classList.toggle("is-active", on); b.setAttribute("aria-selected", String(on)); });'
    'if (!cards.length) return;'
    'let n = 0;'
    'cards.forEach((c) => {'
    'const kindOk = activeKind === "all" || c.dataset.kind === activeKind;'
    'const textOk = !q || (c.dataset.search || "").includes(q);'
    'const show = kindOk && textOk;'
    'c.hidden = !show;'
    'if (show) n++;'
    '});'
    'if (empty) empty.hidden = n > 0;'
    '}'
    'btns.forEach((btn) => btn.addEventListener("click", () => { activeKind = btn.dataset.deskFilter; apply(); }));'
    'document.querySelectorAll("[data-pick-rubrik]").forEach((card) => {'
    'card.style.cursor = "pointer";'
    'card.addEventListener("click", () => { activeKind = card.dataset.pickRubrik; apply(); });'
    '});'
    'if (input) input.addEventListener("input", apply);'
    'apply();'
    '})();'
    '</script>'
)


HOMEPAGE_PORTAL_SECTION = '''<!-- NEWS-SECTION:START -->
        <section id="artikel-portal" class="section-block" aria-labelledby="artikel-portal-heading">
            <div class="shell">
                <div class="section-head">
                    <div>
                        <h2 id="artikel-portal-heading" class="section-title" data-id="Artikel" data-en="Articles">Artikel</h2>
                        <p class="section-sub" data-id="Tulisan berkala dalam dua rubrik terpisah, Nonfiksi dan Fiksi, dimuat pada halaman khusus artikel." data-en="Regular writing across two separate rubrics, Nonfiction and Fiction, published on the dedicated articles page.">Tulisan berkala dalam dua rubrik terpisah, Nonfiksi dan Fiksi, dimuat pada halaman khusus artikel.</p>
                    </div>
                    <a href="artikel/" class="btn-solid" data-id="Buka Halaman Artikel &rarr;" data-en="Open Articles Page &rarr;">Buka Halaman Artikel &rarr;</a>
                </div>
                <div class="portal-cards">
                    <a href="artikel/?rubrik=nonfiksi" class="portal-card">
                        <span class="portal-kicker" data-id="Rubrik Nonfiksi" data-en="Nonfiction Rubric">Rubrik Nonfiksi</span>
                        <h3 data-id="Sosial Humaniora" data-en="Social Sciences &amp; Humanities">Sosial Humaniora</h3>
                        <p data-id="Tulisan faktual seputar sejarah dan budaya Pulau Jawa, tinjauan hukum serta kebijakan publik, dan isu kemasyarakatan." data-en="Factual notes on Javanese history and culture, commentary on law and public policy, and social issues.">Tulisan faktual seputar sejarah dan budaya Pulau Jawa, tinjauan hukum serta kebijakan publik, dan isu kemasyarakatan.</p>
                    </a>
                    <a href="artikel/?rubrik=fiksi" class="portal-card">
                        <span class="portal-kicker" data-id="Rubrik Fiksi" data-en="Fiction Rubric">Rubrik Fiksi</span>
                        <h3 data-id="Cerita &amp; Folklor Jawa-Sunda" data-en="Javanese &amp; Sundanese Folklore Fiction">Cerita &amp; Folklor Jawa-Sunda</h3>
                        <p data-id="Cerita rekaan dan fragmen naratif berlatar Pulau Jawa, terutama tradisi suku Jawa dan Sunda, yang dipisahkan secara jelas dari tulisan nonfiksi." data-en="Imaginative short stories and narratives set in Java, centered on Javanese and Sundanese traditions, clearly separated from nonfiction.">Cerita rekaan dan fragmen naratif berlatar Pulau Jawa, terutama tradisi suku Jawa dan Sunda, yang dipisahkan secara jelas dari tulisan nonfiksi.</p>
                    </a>
                </div>
            </div>
        </section>
        <!-- NEWS-SECTION:END -->'''


def build(root=ROOT):
    artikel_dir = root / 'artikel'
    data = json.loads((root / 'berita.json').read_text(encoding='utf-8'))
    raw_items = data.get('items', [])
    assert isinstance(raw_items, list), 'berita.json "items" must be a list'

    updated_at = data.get('updatedAt') or date.today().isoformat()
    date.fromisoformat(updated_at)

    items = sorted(raw_items, key=lambda item: item['publishedAt'], reverse=True)
    assert len({item['slug'] for item in items}) == len(items), 'Duplicate slug in berita.json'

    normalized_items = []
    for raw in items:
        item = dict(raw)
        assert re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', item['slug']), f"Invalid slug: {item['slug']}"
        if 'kind' in item and item['kind'] is not None:
            assert item['kind'] in ('nonfiksi', 'fiksi'), (
                f"Item '{item['slug']}' kind must be 'nonfiksi' or 'fiksi'"
            )
        item['kind'] = infer_kind(item)
        assert isinstance(item.get('category'), str) and item['category'].strip()
        item['category'] = item['category'].strip()
        if item.get('categoryEn') is not None:
            assert isinstance(item['categoryEn'], str) and item['categoryEn'].strip()
            item['categoryEn'] = item['categoryEn'].strip()
        assert isinstance(item.get('title'), str) and item['title'].strip()
        item['title'] = item['title'].strip()
        if item.get('titleEn') is not None:
            assert isinstance(item['titleEn'], str) and item['titleEn'].strip()
            item['titleEn'] = item['titleEn'].strip()
        assert isinstance(item.get('excerpt'), str) and item['excerpt'].strip()
        item['excerpt'] = item['excerpt'].strip()
        if item.get('excerptEn') is not None:
            assert isinstance(item['excerptEn'], str) and item['excerptEn'].strip()
            item['excerptEn'] = item['excerptEn'].strip()
        date.fromisoformat(item['publishedAt'])
        if item.get('updatedAt'):
            date.fromisoformat(item['updatedAt'])

        if item.get('image'):
            item['image'] = validate_local_image(root, item['image'])
            assert isinstance(item.get('imageAlt'), str) and item['imageAlt'].strip(), (
                f"Item '{item['slug']}' with image must include non-empty imageAlt"
            )
            item['imageAlt'] = item['imageAlt'].strip()
            if item.get('imageAltEn') is not None:
                assert isinstance(item['imageAltEn'], str) and item['imageAltEn'].strip()
                item['imageAltEn'] = item['imageAltEn'].strip()
            if item.get('imageCaption') is not None:
                assert isinstance(item['imageCaption'], str)
                item['imageCaption'] = item['imageCaption'].strip()
            if item.get('imageCaptionEn') is not None:
                assert isinstance(item['imageCaptionEn'], str)
                item['imageCaptionEn'] = item['imageCaptionEn'].strip()

        clean_sources = []
        if item.get('sources') is not None:
            assert isinstance(item['sources'], list), f"Item '{item['slug']}' sources must be a list"
            for s in item['sources']:
                assert isinstance(s, dict) and isinstance(s.get('label'), str) and s['label'].strip()
                url = s.get('url')
                if url is not None:
                    assert isinstance(url, str) and url.startswith(('https://', 'http://'))
                src_entry = {'label': s['label'].strip(), 'url': url}
                if s.get('labelEn') is not None:
                    assert isinstance(s['labelEn'], str) and s['labelEn'].strip()
                    src_entry['labelEn'] = s['labelEn'].strip()
                clean_sources.append(src_entry)
        item['sources'] = clean_sources

        raw_blocks = item.get('paragraphs')
        assert isinstance(raw_blocks, list) and raw_blocks, f"Item '{item['slug']}' needs non-empty paragraphs"
        raw_blocks_en = item.get('paragraphsEn')
        if raw_blocks_en is not None:
            assert isinstance(raw_blocks_en, list) and len(raw_blocks_en) == len(raw_blocks), (
                f"Item '{item['slug']}' paragraphsEn length ({len(raw_blocks_en) if isinstance(raw_blocks_en, list) else 'invalid'}) "
                f"must match paragraphs length ({len(raw_blocks)})"
            )

        clean_blocks = []
        for idx, block in enumerate(raw_blocks):
            paired_en = raw_blocks_en[idx] if raw_blocks_en is not None else None
            if isinstance(block, str):
                assert block.strip(), f"Empty paragraph string in '{item['slug']}'"
                if paired_en is not None:
                    if isinstance(paired_en, str):
                        assert paired_en.strip(), f"Empty paragraphsEn string in '{item['slug']}' at index {idx}"
                        en_text = paired_en.strip()
                    elif isinstance(paired_en, dict) and paired_en.get('type') in (None, 'paragraph'):
                        assert isinstance(paired_en.get('text'), str) and paired_en['text'].strip()
                        en_text = paired_en['text'].strip()
                    else:
                        raise AssertionError(f"Mismatched paragraphsEn block at index {idx} in '{item['slug']}'")
                    clean_blocks.append({'type': 'paragraph', 'text': block.strip(), 'textEn': en_text})
                else:
                    clean_blocks.append(block.strip())
            elif isinstance(block, dict):
                btype = block.get('type')
                if btype == 'paragraph':
                    assert isinstance(block.get('text'), str) and block['text'].strip()
                    entry_block = {'type': 'paragraph', 'text': block['text'].strip()}
                    text_en = block.get('textEn')
                    if text_en is None and paired_en is not None:
                        text_en = paired_en if isinstance(paired_en, str) else paired_en.get('text')
                    if text_en is not None:
                        assert isinstance(text_en, str) and text_en.strip()
                        entry_block['textEn'] = text_en.strip()
                    clean_blocks.append(entry_block)
                elif btype == 'heading':
                    assert isinstance(block.get('text'), str) and block['text'].strip()
                    entry_block = {'type': 'heading', 'text': block['text'].strip()}
                    text_en = block.get('textEn')
                    if text_en is None and paired_en is not None:
                        text_en = paired_en.get('text') if isinstance(paired_en, dict) else paired_en
                    if text_en is not None:
                        assert isinstance(text_en, str) and text_en.strip()
                        entry_block['textEn'] = text_en.strip()
                    clean_blocks.append(entry_block)
                elif btype == 'image':
                    src = validate_local_image(root, block.get('src'))
                    assert isinstance(block.get('alt'), str) and block['alt'].strip(), (
                        f"Inline image in '{item['slug']}' must include non-empty alt"
                    )
                    caption = block.get('caption', '').strip() if isinstance(block.get('caption'), str) else ''
                    entry_block = {'type': 'image', 'src': src, 'alt': block['alt'].strip(), 'caption': caption}
                    alt_en = block.get('altEn') or (paired_en.get('alt') if isinstance(paired_en, dict) else None)
                    caption_en = block.get('captionEn') or (paired_en.get('caption') if isinstance(paired_en, dict) else None)
                    if alt_en is not None:
                        assert isinstance(alt_en, str) and alt_en.strip()
                        entry_block['altEn'] = alt_en.strip()
                    if caption_en is not None:
                        assert isinstance(caption_en, str)
                        entry_block['captionEn'] = caption_en.strip()
                    clean_blocks.append(entry_block)
                else:
                    raise AssertionError(f"Unsupported block type in '{item['slug']}': {btype}")
            else:
                raise AssertionError(f"Paragraph entries in '{item['slug']}' must be string or block object")
        item['paragraphs'] = clean_blocks
        normalized_items.append(item)

    items = normalized_items

    # Homepage keeps a clean portal gateway pointing to the dedicated standalone /artikel/ page
    index_path = root / 'index.html'
    index_html = index_path.read_text(encoding='utf-8')
    assert '<!-- NEWS-SECTION:START -->' in index_html and '<!-- NEWS-SECTION:END -->' in index_html
    index_html = re.sub(
        r'<!-- NEWS-SECTION:START -->.*?<!-- NEWS-SECTION:END -->',
        lambda _: HOMEPAGE_PORTAL_SECTION,
        index_html,
        flags=re.S,
    )
    index_html = re.sub(r'artikel\.css\?v=\d+', f'artikel.css?v={CSS_VERSION}', index_html)
    index_path.write_text(index_html, encoding='utf-8')

    artikel_dir.mkdir(exist_ok=True)
    active_files = {'index.html'} | {f"{item['slug']}.html" for item in items}
    removed = []
    for existing in artikel_dir.glob('*.html'):
        if existing.name not in active_files:
            existing.unlink()
            removed.append(existing.name)

    toolbar_html = (
        '<div class="desk-filter-bar">'
        '<div class="seg-control" role="tablist" aria-label="Filter rubrik artikel" data-aria-id="Filter rubrik artikel" data-aria-en="Filter article rubrics">'
        '<button type="button" class="seg-btn is-active" data-desk-filter="all" role="tab" aria-selected="true">Semua</button>'
        '<button type="button" class="seg-btn" data-desk-filter="nonfiksi" role="tab" aria-selected="false">Nonfiksi</button>'
        '<button type="button" class="seg-btn" data-desk-filter="fiksi" role="tab" aria-selected="false">Fiksi</button>'
        '</div>'
        '<input type="search" id="article-search-input" class="article-filter-input" placeholder="Cari judul atau topik artikel…" '
        'data-placeholder-id="Cari judul atau topik artikel…" data-placeholder-en="Filter articles by title or topic…">'
        '</div>'
    )

    intro_html = (
        '<div class="page-intro">'
        '<h1>Artikel</h1>'
        '<p>Seluruh tulisan dikelompokkan ke dalam dua rubrik, yaitu Nonfiksi (sosial humaniora: sejarah, budaya, hukum, dan isu sosial kemasyarakatan) dan Fiksi (cerita rekaan berlatar tradisi Jawa dan Sunda), agar konteks setiap tulisan jelas bagi pembaca.</p>'
        '</div>\n'
        + RUBRIC_CARDS_HTML
        + toolbar_html
    )

    if items:
        archive_content = (
            '<main id="content" class="shell article-page-main">'
            + intro_html
            + '<section aria-labelledby="archive-list-title"><h2 id="archive-list-title" class="sr-only">Daftar Artikel</h2>'
            f'<div class="news-list">{render_entries(items, "", in_artikel_dir=True)}</div>'
            '<p id="archive-filter-empty" class="news-empty-state" hidden>Tidak ada artikel yang cocok dengan filter ini.</p>'
            '</section></main>'
        )
        archive_robots = 'index,follow'
    else:
        archive_content = (
            '<main id="content" class="shell article-page-main">'
            + intro_html
            + '<section class="news-empty-state" aria-labelledby="empty-title">'
            '<h2 id="empty-title">Belum ada artikel yang diterbitkan.</h2>'
            '<p>Artikel harian pada rubrik Nonfiksi maupun Fiksi akan ditampilkan di halaman khusus ini setelah diterbitkan.</p>'
            '</section></main>'
        )
        archive_robots = 'index,follow'

    (artikel_dir / 'index.html').write_text(
        shell(
            'Artikel',
            'Halaman khusus artikel Khohar Muhamad Fatahurrohman: tulisan nonfiksi sosial humaniora (sejarah, budaya, hukum, dan isu sosial) serta cerita fiksi berlatar Pulau Jawa.',
            'artikel/',
            archive_content,
            robots=archive_robots,
            extra_script=ARCHIVE_FILTER_SCRIPT,
        ),
        encoding='utf-8',
    )

    for item in items:
        kind = item['kind']
        body = render_body_blocks(item['paragraphs'])
        sources_html = render_sources(item['sources'])
        modified = item.get('updatedAt') or item['publishedAt']
        meta_updated = (
            f'<span><span data-language-text data-id="Diperbarui:" data-en="Updated:">Diperbarui:</span> {render_time(modified)}</span>'
            if item.get('updatedAt') and item['updatedAt'] != item['publishedAt']
            else ''
        )
        cover_html = ''
        if item.get('image'):
            cover_src = image_href(item['image'], in_artikel_dir=True)
            cap_id = item.get('imageCaption')
            cap_en = item.get('imageCaptionEn')
            cover_caption = (
                f'<figcaption{lang_attrs(cap_id, cap_en)}>{esc(cap_id)}</figcaption>'
                if cap_id
                else ''
            )
            cover_html = (
                f'\n<figure class="article-cover">'
                f'<img src="{esc(cover_src)}" {alt_attrs(item["imageAlt"], item.get("imageAltEn"))} decoding="async">'
                f'{cover_caption}</figure>'
            )

        if kind == 'fiksi':
            banner_html = (
                '<div class="classification-banner" role="note">'
                '<strong data-id="Rubrik: Fiksi (Cerita Rekaan)" data-en="Rubric: Fiction">Rubrik: Fiksi (Cerita Rekaan)</strong>'
                '<span data-id="Tulisan ini merupakan karya fiksi imajinatif berlatar tradisi atau folklor lokal, bukan laporan peristiwa faktual maupun kajian sejarah." '
                'data-en="This entry is a work of imaginative fiction inspired by local folklore, not factual reporting or historical scholarship.">'
                'Tulisan ini merupakan karya fiksi imajinatif berlatar tradisi atau folklor lokal, bukan laporan peristiwa faktual maupun kajian sejarah.</span>'
                '</div>'
            )
        else:
            banner_html = (
                '<div class="classification-banner" role="note">'
                '<strong data-id="Rubrik: Nonfiksi (Kajian &amp; Fakta)" data-en="Rubric: Nonfiction">Rubrik: Nonfiksi (Kajian &amp; Fakta)</strong>'
                '<span data-id="Tulisan ini merupakan catatan nonfiksi dalam rubrik sosial humaniora yang disusun berdasarkan sumber hukum, literatur sejarah dan budaya, atau informasi faktual yang dapat diverifikasi." '
                'data-en="This entry is a nonfiction article in the social sciences and humanities based on primary legal sources, historical and cultural literature, or verifiable factual reporting.">'
                'Tulisan ini merupakan catatan nonfiksi dalam rubrik sosial humaniora yang disusun berdasarkan sumber hukum, literatur sejarah dan budaya, atau informasi faktual yang dapat diverifikasi.</span>'
                '</div>'
            )

        tag = render_kind_label(kind)
        title_en = item.get('titleEn')
        excerpt_en = item.get('excerptEn')
        cat_en = item.get('categoryEn') or CATEGORY_TRANSLATIONS.get(item['category'])
        cat_inline_id = f'· {item["category"]}'
        cat_inline_en = f'· {cat_en}' if cat_en else None
        content = (
            f'<main id="content" class="shell article-page-main"><article class="news-detail" aria-labelledby="article-title">'
            f'<nav class="article-back-top"><a href="./">&larr; Semua artikel</a></nav>'
            f'{banner_html}'
            f'<div class="news-badges">{tag}<span class="article-cat-inline"{lang_attrs(cat_inline_id, cat_inline_en)}>&middot; {esc(item["category"])}</span></div>'
            f'<h1 id="article-title"{lang_attrs(item["title"], title_en)}>{esc(item["title"])}</h1>\n'
            f'<div class="article-meta"><span>{AUTHOR_NAME}</span>'
            f'<span>{render_time(item["publishedAt"])}</span>'
            f'{meta_updated}</div>\n'
            f'<p class="article-lead"{lang_attrs(item["excerpt"], excerpt_en)}>{esc(item["excerpt"])}</p>'
            f'{cover_html}\n'
            f'<div class="article-body">{body}</div>\n'
            f'{sources_html}\n'
            '<nav class="article-end" aria-label="Navigasi artikel" data-aria-id="Navigasi artikel" data-aria-en="Article navigation"><a href="./">&larr; Semua artikel</a></nav>'
            '</article></main>'
        )
        canonical = f"artikel/{item['slug']}.html"
        in_lang = ['id', 'en'] if (title_en or excerpt_en) else 'id'
        schema = {
            '@context': 'https://schema.org',
            '@type': 'CreativeWork' if kind == 'fiksi' else 'NewsArticle',
            'headline': item['title'],
            'description': item['excerpt'],
            'genre': 'Fiction' if kind == 'fiksi' else item['category'],
            'url': f'{SITE_URL}/{canonical}',
            'inLanguage': in_lang,
            'datePublished': item['publishedAt'],
            'dateModified': modified,
            'author': {
                '@type': 'Person',
                'name': AUTHOR_NAME,
                'url': f'{SITE_URL}/',
            },
            'publisher': {
                '@type': 'Person',
                'name': AUTHOR_NAME,
                'url': f'{SITE_URL}/',
            },
        }
        if title_en:
            schema['alternativeHeadline'] = title_en
        if item.get('image'):
            schema['image'] = f'{SITE_URL}/{item["image"]}'

        (root / canonical).write_text(
            shell(
                item['title'],
                item['excerpt'],
                canonical,
                content,
                schema=schema,
                og_image=item.get('image'),
                og_type='article',
                title_en=title_en,
                description_en=excerpt_en,
            ),
            encoding='utf-8',
        )

    sitemap_urls = ['', 'artikel/']
    if items:
        sitemap_urls.extend(f"artikel/{item['slug']}.html" for item in items)

    sitemap = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for path in sitemap_urls:
        sitemap += f'  <url><loc>{SITE_URL}/{path}</loc><lastmod>{updated_at}</lastmod></url>\n'
    (root / 'sitemap.xml').write_text(sitemap + '</urlset>\n', encoding='utf-8')

    print(
        f'Built standalone /artikel/ page ({len(items)} published items) & sitemap'
        + (f'; removed {len(removed)} stale file(s): {", ".join(sorted(removed))}' if removed else '.')
    )


if __name__ == '__main__':
    build()
