"""Helper CLI untuk menambah tulisan harian (Nonfiksi HTN / Sejarah Jawa / Fiksi) dan langsung build situs.

Contoh pemakaian:
  python scripts/new-post.py --kind nonfiksi --category "Hukum Tata Negara" --title "Dinamika Pengujian Undang-Undang di MK" --excerpt "Catatan singkat perkembangan pengujian undang-undang." --body "Paragraf pertama..." "Paragraf kedua..."
  python scripts/new-post.py --kind nonfiksi --category "Sejarah & Budaya Jawa" --title "Jejak Istilah Pelet dalam Naskah dan Tradisi Lisan Jawa" --excerpt "Tinjauan sejarah sosial mengenai kepercayaan pelet di masyarakat agraris Jawa." --body "Paragraf pertama..."
  python scripts/new-post.py --kind fiksi --category "Cerita Fiksi" --title "Malam Jumat di Pinggir Bengawan" --excerpt "Cerita pendek berlatar desa di tepi sungai." --body "Paragraf cerita..."
"""
import argparse
from datetime import date
import importlib.util
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def run_build():
    spec = importlib.util.spec_from_file_location('build_news', Path(__file__).resolve().parent / 'build-news.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.build(ROOT)


def slugify(text):
    s = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')
    return s or f'tulisan-{date.today().isoformat()}'


def main():
    parser = argparse.ArgumentParser(description='Tambah tulisan baru ke berita.json lalu build halaman statis.')
    parser.add_argument('--kind', required=True, choices=['nonfiksi', 'fiksi'], help='Wajib: nonfiksi atau fiksi')
    parser.add_argument('--category', required=True, help='Contoh: "Hukum Tata Negara", "Sejarah & Budaya Jawa", "Cerita Fiksi"')
    parser.add_argument('--category-en', default='', help='Kategori dalam bahasa Inggris (opsional)')
    parser.add_argument('--title', required=True, help='Judul tulisan')
    parser.add_argument('--title-en', default='', help='Judul tulisan dalam bahasa Inggris (opsional)')
    parser.add_argument('--excerpt', required=True, help='Ringkasan 1-2 kalimat')
    parser.add_argument('--excerpt-en', default='', help='Ringkasan dalam bahasa Inggris (opsional)')
    parser.add_argument('--slug', default='', help='Slug URL opsional (otomatis dari judul jika dikosongkan)')
    parser.add_argument('--date', default=date.today().isoformat(), help='Tanggal terbit YYYY-MM-DD')
    parser.add_argument('--body', nargs='+', required=True, help='Satu atau beberapa paragraf isi tulisan')
    parser.add_argument('--body-en', nargs='*', default=None, help='Paragraf bahasa Inggris sejajar dengan --body (opsional)')
    args = parser.parse_args()

    berita_path = ROOT / 'berita.json'
    data = json.loads(berita_path.read_text(encoding='utf-8'))
    slug = args.slug.strip() or slugify(args.title)

    if any(item.get('slug') == slug for item in data.get('items', [])):
        raise SystemExit(f"Slug '{slug}' sudah ada di berita.json. Gunakan --slug lain.")

    entry = {
        'slug': slug,
        'kind': args.kind,
        'category': args.category.strip(),
        'title': args.title.strip(),
        'publishedAt': args.date,
        'excerpt': args.excerpt.strip(),
        'paragraphs': [p.strip() for p in args.body if p.strip()],
    }
    if args.category_en.strip():
        entry['categoryEn'] = args.category_en.strip()
    if args.title_en.strip():
        entry['titleEn'] = args.title_en.strip()
    if args.excerpt_en.strip():
        entry['excerptEn'] = args.excerpt_en.strip()
    if args.body_en:
        entry['paragraphsEn'] = [p.strip() for p in args.body_en if p.strip()]
    data.setdefault('items', []).insert(0, entry)
    data['updatedAt'] = date.today().isoformat()
    berita_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    run_build()
    print(f"Selesai! Halaman tersedia di: artikel/{slug}.html")


if __name__ == '__main__':
    main()
