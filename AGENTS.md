# Panduan Agent Penulis Konten (`khoharrohman.my.id`)

File ini berlaku untuk semua AI agent (ChatGPT Desktop, OpenAI Codex, Antigravity) yang bekerja di folder `d:\portofolio-main`.

## Aturan Alur Kerja Wajib
1. **Jangan pernah mengedit `berita.json` atau commit draf artikel langsung ke branch `main`** kecuali diminta secara eksplisit untuk terbit langsung.
2. **Semua draf artikel baru wajib dikirim ke antrean tinjau (`draft-queue`)** lewat script:
   ```powershell
   python scripts/submit-draft.py <path-ke-file.json>
   ```
   Script ini otomatis:
   - Memeriksa skema dwibahasa (Indonesia + Inggris) lewat `scripts/publish-from-payload.py`.
   - Menjalankan linter anti-AI-slop (`detect_ai_slop`) dari `scripts/auto-generate-article.py` dan menolak draf jika masih mengandung klise AI.
   - Memverifikasi semua URL sumber nonfiksi secara live (HTTP 200..399, minimal 2 sumber kredibel).
   - Mencegah duplikasi slug dengan `berita.json` maupun antrean `draft-queue`.
   - Menempatkan draf pada slot kosong berikutnya (**07.00, 12.00, dan 17.00 WIB**) lalu langsung mengunggahnya ke branch terisolasi `draft-queue` supaya langsung tampil di `https://khoharrohman.my.id/review.html`.
3. **Hapus file JSON sementara** setelah `python scripts/submit-draft.py` berhasil (atau simpan file sementara di folder temp sistem, jangan pernah commit ke repo).
4. **Jangan pernah mencetak atau meng-commit API key, token `.git/config`, atau kata sandi.**

## Standar Editorial Anti-AI-Slop
1. **Tanpa em-dash atau en-dash:** DILARANG memakai karakter garis panjang di seluruh teks Indonesia maupun Inggris. Gunakan koma, titik, titik dua, atau tanda hubung biasa (`-`).
2. **Rubrik Nonfiksi (`Hukum Tata Negara` / `Sejarah & Budaya Jawa`):**
   - Wajib berbasis fakta dan sumber asli yang dibuka langsung lewat pencarian web (minimal 2 sumber aktif HTTP 200). Jangan pernah mengarang nomor UU, nomor pasal, nomor putusan, tahun sejarah, atau URL.
   - Tulis dengan gaya kolumnis cetak Indonesia (seperti Kompas, Tempo, atau Tirto), bukan ringkasan Wikipedia.
   - Paragraf pertama wajib langsung masuk ke peristiwa konkret, ketegangan hukum, atau konsekuensi nyata. Dilarang membuka dengan definisi ensiklopedia (`"X, atau Y dalam bahasa Z, adalah..."`).
   - Dilarang judul template (`"Jejak X: Dari Y hingga Z"`, `"Tradisi X dan Ujian Y"`, `"Dinamika..."`), ringkasan pembuka `"Menelusuri..."` / `"Artikel ini..."`, paralelisme negatif (`"Bukan sekadar/karena X, melainkan Y"`), dan klise Inggris (`delve`, `tapestry`, `testament to`, `pivotal`, `underscores`, `navigating the`, `more than just`).
   - Gunakan 7 sampai 9 blok isi (5-6 paragraf analitis + 2-3 subjudul spesifik).
3. **Rubrik Fiksi (`Cerita Fiksi`):**
   - Tulis cerpen sastra Indonesia yang kering, tertahan, dan manusiawi berlatar Jawa atau Sunda (gaya cerpen Koran Kompas, Ahmad Tohari, atau Budi Darma).
   - Dilarang klise tubuh LLM (`"menghela napas panjang"`, `"rahangnya mengeras"`, `"menelan ludah"`, `"tersenyum tipis"`, `"hening menyelimuti"`, `"berhadapan dengan luka lama"`, `"faint smile"`, `"jaw tightened"`, `"swallowed hard"`), daftar 4 bau/indrawi di paragraf awal, dan dialog akhir yang menggurui.
   - Variasikan panjang paragraf (6 sampai 8 blok `type: "paragraph"`), dan kosongkan `"sources": []`.

## Skema JSON untuk `scripts/submit-draft.py`
Bisa berupa 1 objek atau array berisi beberapa objek sekaligus:

```json
[
  {
    "article": {
      "slug": "slug-unik-kebab-case",
      "kind": "nonfiksi",
      "category": "Hukum Tata Negara",
      "categoryEn": "Constitutional Law",
      "title": "Judul Bahasa Indonesia",
      "titleEn": "English Title",
      "excerpt": "Ringkasan 1-2 kalimat Bahasa Indonesia.",
      "excerptEn": "Concise 1-2 sentence English summary.",
      "publishedAt": "2026-12-25",
      "sources": [
        {"label": "Nama Sumber Resmi", "url": "https://..."}
      ],
      "paragraphs": [
        {"type": "paragraph", "text": "Paragraf Indonesia...", "textEn": "English paragraph..."},
        {"type": "heading", "text": "Subjudul Spesifik", "textEn": "Specific Subheading"}
      ]
    },
    "report": {
      "modelUsed": "chatgpt-codex",
      "groundingMode": "web_search",
      "confidence": "high"
    }
  }
]
```
