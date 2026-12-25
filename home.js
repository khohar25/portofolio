/* Interactive system for khoharrohman.my.id: theme switcher, Fiksi/Nonfiksi book showcase (Web & Fizzo), article filters, command search. */
(() => {
  'use strict';

  const DEFAULT_BOOKS = [
    {
      slug: 'rajah-kolocokro',
      num: '01',
      kind: 'fiksi',
      edition: 'fizzo',
      title: 'Rajah Kolocokro',
      cover: 'cover_rajah_kolocokro.webp',
      genre: 'Tradisi Jawa',
      genreEn: 'Javanese Tradition',
      description: 'Tentang simbolisme rajah di tanah Jawa, warisan leluhur, dan beban moral yang harus ditanggung oleh orang yang mewarisinya.',
      descriptionEn: 'Examines the symbolism of a Javanese rajah talisman, ancestral inheritance, and the moral weight borne by those who inherit it.',
      fizzoUrl: 'https://www.fizzo.org/page/share/?bid=7305462020474666186&isNew=1&from=copy_link&group=2&d=7594464234611144441&u=7368819250702169327&language=id&region=ID',
      pdfUrl: null,
      chapters: []
    },
    {
      slug: 'ilmu-ajian-brajamusti',
      num: '02',
      kind: 'fiksi',
      edition: 'fizzo',
      title: 'Ilmu Ajian Brajamusti',
      cover: 'cover_ilmu_ajian_brajamusti.webp',
      genre: 'Dunia Persilatan',
      genreEn: 'Martial Lore',
      description: 'Kisah disiplin perguruan silat, murid yang diuji kesetiaannya kepada guru, dan pertanyaan lama soal untuk apa kekuatan dipakai.',
      descriptionEn: 'Follows the discipline of a traditional silat school, a student whose loyalty to his teacher is tested, and the ethics of strength.',
      fizzoUrl: 'https://www.fizzo.org/page/share/?bid=7313071067822554314&isNew=1&from=copy_link&group=2&d=7594464234611144441&u=7368819250702169327&language=id&region=ID',
      pdfUrl: null,
      chapters: []
    },
    {
      slug: 'ilmu-debus',
      num: '03',
      kind: 'fiksi',
      edition: 'fizzo',
      title: 'Ilmu Debus',
      cover: 'cover_ilmu_debus.webp',
      genre: 'Budaya Banten',
      genreEn: 'Banten Heritage',
      description: 'Berlatar kesenian debus di Banten. Menyoroti laku tirakat, keteguhan batin pelaku tradisi, dan upaya bertahan di tengah perubahan zaman.',
      descriptionEn: 'Set around Banten’s debus martial tradition, portraying ascetic discipline, inner endurance, and a community craft surviving social change.',
      fizzoUrl: 'https://www.fizzo.org/page/share/?bid=7284278721647738058&isNew=1&from=copy_link&group=2&d=7594464234611144441&u=7368819250702169327&language=id&region=ID',
      pdfUrl: null,
      chapters: []
    },
    {
      slug: 'pelet-pandangan-pertama',
      num: '04',
      kind: 'fiksi',
      edition: 'fizzo',
      title: 'Pelet Pandangan Pertama',
      cover: 'cover_pelet_pandangan_pertama.webp',
      genre: 'Romansa & Folklor',
      genreEn: 'Romance & Folklore',
      description: 'Romansa keseharian masyarakat kampung Jawa yang berbenturan dengan mitos pelet serta relasi sosial di sekitarnya.',
      descriptionEn: 'An everyday romance in a Javanese community where personal relationships collide with local folklore surrounding love charms.',
      fizzoUrl: 'https://www.fizzo.org/page/share/?bid=7305258678230187258&isNew=1&from=copy_link&group=2&d=7594464234611144441&u=7368819250702169327&language=id&region=ID',
      pdfUrl: null,
      chapters: []
    },
    {
      slug: 'batal-sejak-semula',
      num: '05',
      kind: 'fiksi',
      edition: 'web',
      title: 'Batal Sejak Semula',
      cover: 'cover_batal_sejak_semula.webp',
      genre: 'Fiksi Hukum & Politik',
      genreEn: 'Legal & Political Fiction',
      description: 'Kisah tentang satu surat penyetaraan ijazah yang batal di pengadilan administrasi, satu kursi kekuasaan yang goyah, dan pasal-pasal konstitusi yang diuji di meja orang biasa. Edisi naskah lengkap 481 halaman (30 bab dengan 151 ilustrasi).',
      descriptionEn: 'A story of one administrative decree annulled in court, one seat of power left hanging, and constitutional clauses tested on the desks of ordinary citizens. Complete 481-page edition (30 chapters with 151 illustrations).',
      fizzoUrl: null,
      pdfUrl: null,
      bookDataUrl: null,
      flipbookPdf: 'buku/batal-sejak-semula/naskah.pdf',
      tocUrl: 'buku/batal-sejak-semula/toc.json',
      pagesCount: 481,
      chapters: []
    },
    {
      slug: 'cukup-mencatat-1-kursi',
      num: '06',
      kind: 'fiksi',
      edition: 'web',
      title: 'Cukup Mencatat, Jilid 1: Kursi',
      cover: 'cover_cukup_mencatat_1_kursi.webp',
      genre: 'Satire Politik & Arsip',
      genreEn: 'Political & Archival Satire',
      description: 'Harjuna Mahadika, mantan penyiar radio yang suaranya sanggup meninabobokan negeri, maju ke panggung pemilu membawa janji perubahan. Dari balik meja kecilnya di Kantor Arsip Negara, Danu Wirasatya mencatat tanggal yang dimajukan, kuitansi kampanye yang diubah, dan satu map Nota Dinas 001 yang ia selamatkan dari api pemusnahan. Edisi naskah lengkap 494 halaman (Prolog, 32 bab, 2 catatan selingan, Epilog, dengan 100 ilustrasi).',
      descriptionEn: 'Harjuna Mahadika, a former radio host whose voice could lull a nation to sleep, enters an election promising change. From a modest desk at the State Archives, clerk Danu Wirasatya records backdated stamps, altered campaign receipts, and one secret dossier rescued from destruction. Complete 494-page edition (Prologue, 32 chapters, 2 interludes, Epilogue, with 100 illustrations).',
      fizzoUrl: null,
      pdfUrl: null,
      bookDataUrl: null,
      flipbookPdf: 'buku/cukup-mencatat-1-kursi/naskah.pdf',
      tocUrl: 'buku/cukup-mencatat-1-kursi/toc.json',
      pagesCount: 494,
      chapters: []
    }
  ];

  let books = DEFAULT_BOOKS;
  const getLang = () => (window.SiteLanguage?.current === 'en' ? 'en' : 'id');
  const pad2 = (n) => String(n).padStart(2, '0');

  function getBookKind(book) {
    return String(book.kind || 'fiksi').toLowerCase() === 'nonfiksi' ? 'nonfiksi' : 'fiksi';
  }

  function getBookEdition(book) {
    if (book.edition === 'web' || book.edition === 'fizzo' || book.edition === 'hybrid') return book.edition;
    const hasWeb = Boolean(book.flipbookPdf) || Boolean(book.bookDataUrl) || Boolean(book.pdfUrl) || (Array.isArray(book.chapters) && book.chapters.length > 0);
    if (hasWeb && !book.fizzoUrl) return 'web';
    if (hasWeb && book.fizzoUrl) return 'hybrid';
    return 'fizzo';
  }

  function hasLocalReader(book) {
    return Boolean(book.flipbookPdf) || Boolean(book.bookDataUrl) || Boolean(book.pdfUrl) || (Array.isArray(book.chapters) && book.chapters.length > 0);
  }

  // Keep "Artikel" links pointing to the dedicated standalone /artikel/ page
  const extReadEl = document.getElementById('inspector-ext-read');

  // 1. Light / Dark Theme Switcher
  const themeBtn = document.getElementById('theme-toggle');
  themeBtn?.addEventListener('click', () => {
    const current = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
    const next = current === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    try { localStorage.setItem('siteTheme', next); } catch { /* Optional storage */ }
  });

  // 2. Mobile navigation drawer
  const menuBtn = document.getElementById('menu-toggle');
  const mobileNav = document.getElementById('mobile-nav');
  if (menuBtn && mobileNav) {
    const closeMenu = () => {
      menuBtn.setAttribute('aria-expanded', 'false');
      mobileNav.hidden = true;
    };
    menuBtn.addEventListener('click', () => {
      const open = menuBtn.getAttribute('aria-expanded') === 'true';
      menuBtn.setAttribute('aria-expanded', String(!open));
      mobileNav.hidden = open;
    });
    mobileNav.querySelectorAll('a').forEach((link) => link.addEventListener('click', closeMenu));
  }

  // 3. Scroll progress meter & ordered scroll-spy
  const meter = document.getElementById('scroll-meter');
  const navLinks = Array.from(document.querySelectorAll('.primary-nav .nav-link'));

  const updateScrollState = () => {
    const max = document.documentElement.scrollHeight - window.innerHeight;
    if (meter) {
      const pct = max > 0 ? Math.min(100, Math.max(0, (window.scrollY / max) * 100)) : 0;
      meter.style.width = `${pct}%`;
    }
    const probe = window.scrollY + 160;
    const watched = navLinks
      .filter((link) => (link.getAttribute('href') || '').startsWith('#'))
      .map((link) => document.querySelector(link.getAttribute('href')))
      .filter(Boolean)
      .sort((a, b) => a.offsetTop - b.offsetTop);

    let activeId = '';
    for (const sec of watched) {
      if (sec.offsetTop <= probe) activeId = `#${sec.id}`;
    }
    navLinks.forEach((link) => {
      link.classList.toggle('is-active', link.getAttribute('href') === activeId);
    });
  };
  window.addEventListener('scroll', updateScrollState, { passive: true });
  updateScrollState();

  // 4. Interactive Book Showcase (Rubrik: Fiksi & Nonfiksi; Edisi: Web & Fizzo)
  let currentBookKind = 'all';
  let activeBookIndex = 0;

  const coverGrid = document.getElementById('cover-grid');
  const showcaseLayout = document.getElementById('showcase-layout');
  const editionEmpty = document.getElementById('edition-empty');
  const editionEmptyText = document.getElementById('edition-empty-text');
  const kindEl = document.getElementById('inspector-kind');
  const editionEl = document.getElementById('inspector-edition');
  const metaEl = document.getElementById('inspector-meta');
  const titleEl = document.getElementById('inspector-title');
  const descEl = document.getElementById('inspector-desc');
  const webReadEl = document.getElementById('inspector-web-read');
  const readerEl = document.getElementById('inspector-reader');
  const counterEl = document.getElementById('book-counter');
  const prevBtn = document.getElementById('book-prev');
  const nextBtn = document.getElementById('book-next');
  const kindFilterBtns = Array.from(document.querySelectorAll('#book-kind-filter .seg-btn[data-book-kind]'));

  function visibleIndices() {
    const out = [];
    books.forEach((b, idx) => {
      const k = getBookKind(b);
      if (currentBookKind === 'all' || currentBookKind === k) out.push(idx);
    });
    return out;
  }

  function renderShelfTiles() {
    if (!coverGrid) return;
    const en = getLang() === 'en';
    coverGrid.innerHTML = '';
    books.forEach((book, idx) => {
      const k = getBookKind(book);
      const ed = getBookEdition(book);
      const num = book.num || pad2(idx + 1);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'book-tile';
      btn.setAttribute('role', 'option');
      btn.dataset.book = String(idx);
      btn.dataset.kind = k;
      btn.dataset.edition = ed;

      const frame = document.createElement('span');
      frame.className = 'book-3d';
      const img = document.createElement('img');
      img.src = book.cover;
      img.width = 700;
      img.height = 993;
      img.loading = 'lazy';
      img.decoding = 'async';
      img.alt = en ? `Cover of ${book.title}` : `Sampul ${book.title}`;
      frame.appendChild(img);

      const indexSpan = document.createElement('span');
      indexSpan.className = 'tile-index';
      indexSpan.textContent = num;

      const titleSpan = document.createElement('span');
      titleSpan.className = 'tile-title notranslate';
      titleSpan.textContent = book.title;

      btn.append(frame, indexSpan, titleSpan);
      btn.addEventListener('click', () => {
        if (activeBookIndex === idx && book.flipbookPdf) {
          location.href = `baca.html?buku=${encodeURIComponent(book.slug)}&lang=${getLang()}`;
          return;
        }
        selectBook(idx);
      });
      btn.addEventListener('keydown', (e) => {
        const vis = visibleIndices();
        if (!vis.length) return;
        const pos = Math.max(0, vis.indexOf(activeBookIndex));
        if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
          e.preventDefault();
          const nextIdx = vis[(pos + 1) % vis.length];
          selectBook(nextIdx);
          coverGrid.querySelector(`.book-tile[data-book="${nextIdx}"]`)?.focus();
        } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
          e.preventDefault();
          const prevIdx = vis[(pos - 1 + vis.length) % vis.length];
          selectBook(prevIdx);
          coverGrid.querySelector(`.book-tile[data-book="${prevIdx}"]`)?.focus();
        }
      });
      coverGrid.appendChild(btn);
    });
  }

  function syncShelfVisibility() {
    const vis = visibleIndices();
    const en = getLang() === 'en';
    const tiles = Array.from(document.querySelectorAll('#cover-grid .book-tile'));
    tiles.forEach((tile) => {
      const idx = Number(tile.dataset.book);
      tile.hidden = !vis.includes(idx);
    });

    const isEmpty = vis.length === 0;
    if (editionEmpty) editionEmpty.hidden = !isEmpty;
    if (editionEmptyText && isEmpty) {
      if (currentBookKind === 'nonfiksi') {
        editionEmptyText.textContent = en
          ? 'Nonfiction books are currently in preparation.'
          : 'Buku untuk kategori Nonfiksi sedang disiapkan.';
      } else {
        editionEmptyText.textContent = en
          ? 'No books in this category yet.'
          : 'Belum ada buku pada kategori ini.';
      }
    }
    if (showcaseLayout) showcaseLayout.hidden = isEmpty;
    if (prevBtn) prevBtn.disabled = vis.length <= 1;
    if (nextBtn) nextBtn.disabled = vis.length <= 1;

    if (!isEmpty) {
      if (!vis.includes(activeBookIndex)) activeBookIndex = vis[0];
      selectBook(activeBookIndex);
    } else if (counterEl) {
      counterEl.textContent = '00 / 00';
    }
  }

  function selectBook(index) {
    const vis = visibleIndices();
    if (!vis.length) return;
    activeBookIndex = vis.includes(index) ? index : vis[0];
    const book = books[activeBookIndex];
    const en = getLang() === 'en';
    const kind = getBookKind(book);
    const ed = getBookEdition(book);
    const localReadable = hasLocalReader(book);
    const hasExt = Boolean(book.externalUrl || book.fizzoUrl);
    const extHref = book.externalUrl || book.fizzoUrl || '';
    const posInVis = vis.indexOf(activeBookIndex) + 1;

    const tiles = Array.from(document.querySelectorAll('#cover-grid .book-tile'));
    tiles.forEach((btn) => {
      const selected = Number(btn.dataset.book) === activeBookIndex;
      btn.classList.toggle('is-selected', selected);
      btn.setAttribute('aria-selected', String(selected));
    });

    if (counterEl) counterEl.textContent = `${pad2(posInVis)} / ${pad2(vis.length)}`;

    const num = book.num || pad2(activeBookIndex + 1);
    const genre = en ? (book.genreEn || book.themeEn || book.genre || book.theme) : (book.genre || book.theme);
    if (metaEl) metaEl.textContent = `${en ? 'Book' : 'Buku'} ${num} · ${genre}`;
    if (titleEl) titleEl.textContent = book.title;
    if (descEl) descEl.textContent = en ? (book.descriptionEn || book.description) : book.description;

    const baseReaderUrl = new URL(`baca.html?buku=${encodeURIComponent(book.slug)}`, location.href);
    baseReaderUrl.searchParams.set('lang', getLang());

    if (webReadEl) {
      if (localReadable || ed === 'web') {
        webReadEl.hidden = false;
        webReadEl.href = `${baseReaderUrl.pathname}${baseReaderUrl.search}#reader-view`;
      } else {
        webReadEl.hidden = true;
      }
    }

    if (extReadEl) {
      if (hasExt && ed !== 'web') {
        extReadEl.hidden = false;
        extReadEl.href = extHref;
        extReadEl.className = localReadable ? 'btn-line' : 'btn-solid';
      } else {
        extReadEl.hidden = true;
      }
    }

    if (readerEl) {
      if (localReadable || ed === 'web') {
        readerEl.hidden = true;
      } else {
        readerEl.hidden = false;
        readerEl.href = `${baseReaderUrl.pathname}${baseReaderUrl.search}`;
      }
    }
  }

  kindFilterBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      currentBookKind = btn.dataset.bookKind || 'all';
      kindFilterBtns.forEach((b) => {
        const active = b === btn;
        b.classList.toggle('is-active', active);
        b.setAttribute('aria-selected', String(active));
      });
      syncShelfVisibility();
    });
  });

  prevBtn?.addEventListener('click', () => {
    const vis = visibleIndices();
    if (vis.length <= 1) return;
    const pos = Math.max(0, vis.indexOf(activeBookIndex));
    selectBook(vis[(pos - 1 + vis.length) % vis.length]);
  });
  nextBtn?.addEventListener('click', () => {
    const vis = visibleIndices();
    if (vis.length <= 1) return;
    const pos = Math.max(0, vis.indexOf(activeBookIndex));
    selectBook(vis[(pos + 1) % vis.length]);
  });

  renderShelfTiles();
  syncShelfVisibility();

  fetch('./buku.json', { cache: 'no-cache' })
    .then((r) => (r.ok ? r.json() : null))
    .then((data) => {
      if (Array.isArray(data) && data.length > 0) {
        books = data;
        renderShelfTiles();
        syncShelfVisibility();
      }
    })
    .catch(() => { /* Keep fallback books if offline */ });

  // 5. Homepage Articles Filter (Semua | Nonfiksi | Fiksi)
  const newsFilterBtns = Array.from(document.querySelectorAll('[data-news-filter]'));
  const newsItems = Array.from(document.querySelectorAll('#articles .news-item[data-kind]'));
  const newsFilterEmpty = document.getElementById('news-filter-empty');
  if (newsFilterBtns.length && newsItems.length) {
    newsFilterBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const kind = btn.dataset.newsFilter || 'all';
        newsFilterBtns.forEach((b) => {
          const active = b === btn;
          b.classList.toggle('is-active', active);
          b.setAttribute('aria-selected', String(active));
        });
        let shown = 0;
        newsItems.forEach((card) => {
          const match = kind === 'all' || card.dataset.kind === kind;
          card.hidden = !match;
          if (match) shown += 1;
        });
        if (newsFilterEmpty) newsFilterEmpty.hidden = shown > 0;
      });
    });
  }

  // 6. Direct Email Copy & Anti-Spam AJAX Contact Form
  // Replace FORMSUBMIT_TARGET with FormSubmit's random activation token string once received via email.
  const FORMSUBMIT_TARGET = 'khoharrohman@gmail.com';
  const contactForm = document.getElementById('contact-form');
  const contactSubmit = document.getElementById('contact-submit');
  const contactStatus = document.getElementById('contact-status');
  const mailtoFallback = document.getElementById('contact-mailto-fallback');
  const pageLoadedAt = Date.now();
  const COOLDOWN_MS = 120000; // 2-minute cooldown per sender
  const COOLDOWN_KEY = 'khohar_contact_last_sent';
  const SPAM_PATTERNS = /\b(slot\s*gacor|judi\s*online|maxwin|togel|casino|viagra|cialis|crypto\s*airdrop)\b|<a\s+href=|\[url=/i;
  let humanInteracted = false;

  if (contactForm && contactSubmit && contactStatus) {
    contactForm.addEventListener('focusin', () => { humanInteracted = true; }, { once: true });

    const showStatus = (text, isOk = false) => {
      contactStatus.className = isOk ? 'form-status is-ok' : 'form-status';
      contactStatus.textContent = text;
      contactStatus.hidden = false;
    };

    contactForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const en = getLang() === 'en';
      const honey = contactForm.querySelector('input[name="_honey"]');

      // Layer 1: Honeypot & anti-bot speed/interaction trap
      if ((honey && honey.value) || !humanInteracted || (Date.now() - pageLoadedAt < 3500)) {
        contactForm.reset();
        return;
      }

      // Layer 2: 2-minute per-browser rate-limit cooldown
      try {
        const lastSent = Number(localStorage.getItem(COOLDOWN_KEY) || 0);
        const remaining = COOLDOWN_MS - (Date.now() - lastSent);
        if (remaining > 0) {
          const secs = Math.ceil(remaining / 1000);
          showStatus(
            en
              ? `Please wait ${secs}s before sending another message.`
              : `Mohon tunggu ${secs} detik sebelum mengirim pesan berikutnya.`
          );
          return;
        }
      } catch { /* Storage unavailable */ }

      const name = (document.getElementById('f-name')?.value || '').trim();
      const email = (document.getElementById('f-email')?.value || '').trim();
      const message = (document.getElementById('f-msg')?.value || '').trim();

      // Layer 3: Input length, email format, link-flood & spam-keyword check
      const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email);
      if (name.length < 2) {
        showStatus(en ? 'Please enter your name or organization.' : 'Mohon isi nama atau instansi Anda.');
        return;
      }
      if (!emailValid) {
        showStatus(en ? 'Please enter a valid email address.' : 'Mohon masukkan alamat surel yang valid.');
        return;
      }
      if (message.length < 12) {
        showStatus(
          en
            ? 'Your message is too short (minimum 12 characters).'
            : 'Pesan terlalu singkat (minimal 12 karakter).'
        );
        return;
      }
      const urlMatches = message.match(/https?:\/\/|www\./gi) || [];
      if (urlMatches.length > 2 || SPAM_PATTERNS.test(`${name} ${message}`)) {
        showStatus(
          en
            ? 'Message rejected by spam filter (avoid promotional links).'
            : 'Pesan ditolak oleh filter anti-spam (hindari tautan promosi berlebih).'
        );
        return;
      }

      const subject = `Pesan dari ${name} (khoharrohman.my.id)`;
      const mailtoBody = `Nama / Instansi: ${name}\nEmail: ${email}\n\n${message}`;
      const mailtoHref = `mailto:khoharrohman@gmail.com?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(mailtoBody)}`;
      if (mailtoFallback) {
        mailtoFallback.href = mailtoHref;
        mailtoFallback.hidden = true;
      }

      contactSubmit.disabled = true;
      contactSubmit.textContent = en ? 'Sending…' : 'Mengirim…';
      contactStatus.hidden = true;

      try {
        const endpoint = ['https://formsubmit.co/ajax', FORMSUBMIT_TARGET].join('/');
        const res = await fetch(endpoint, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
          },
          body: JSON.stringify({
            name,
            email,
            _replyto: email,
            message,
            _subject: subject,
            _template: 'table',
            _captcha: 'false'
          })
        });
        const data = await res.json().catch(() => ({}));
        const ok = res.ok && (data.success === true || data.success === 'true');
        if (ok) {
          try { localStorage.setItem(COOLDOWN_KEY, String(Date.now())); } catch { /* Optional */ }
          showStatus(
            en
              ? 'Your message has been sent directly to Khohar’s inbox. Thank you.'
              : 'Pesan berhasil dikirim langsung ke surel Khohar. Terima kasih.',
            true
          );
          contactForm.reset();
        } else {
          const msg = String(data.message || '').toLowerCase();
          if (mailtoFallback) mailtoFallback.hidden = false;
          if (msg.includes('activation') || msg.includes('activate')) {
            showStatus(
              en
                ? 'One-time form activation email has just been sent to khoharrohman@gmail.com (check Inbox/Spam and click Activate Form). Meanwhile, you can send immediately via the Email App button above.'
                : 'Email aktivasi sekali-klik baru saja dikirim ke khoharrohman@gmail.com (cek Inbox atau folder Spam lalu klik Activate Form). Untuk saat ini, Anda juga bisa klik "Kirim via Aplikasi Email" di atas.'
            );
          } else {
            showStatus(
              en
                ? 'Could not reach the mail relay. Click "Send via Email App" above so your message sends directly.'
                : 'Gagal terhubung ke peladen formulir. Klik tombol "Kirim via Aplikasi Email" di atas agar pesan langsung terkirim.'
            );
          }
        }
      } catch {
        if (mailtoFallback) mailtoFallback.hidden = false;
        showStatus(
          en
            ? 'Network blocked the form relay. Click "Send via Email App" above to send your message directly.'
            : 'Koneksi ke peladen formulir terhalang. Klik "Kirim via Aplikasi Email" di atas untuk mengirim langsung.'
        );
      } finally {
        contactSubmit.disabled = false;
        contactSubmit.textContent = en ? 'Send Message' : 'Kirim Pesan';
      }
    });
  }

  const copyBtn = document.getElementById('copy-email');
  const copyToast = document.getElementById('copy-toast');
  let toastTimer = null;
  if (copyBtn && copyToast) {
    copyBtn.addEventListener('click', async () => {
      const addr = copyBtn.dataset.email || 'khoharrohman@gmail.com';
      try {
        await navigator.clipboard.writeText(addr);
        copyToast.textContent = getLang() === 'en' ? 'Email copied to clipboard.' : 'Alamat surel tersalin.';
        copyToast.hidden = false;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { copyToast.hidden = true; }, 2600);
      } catch {
        location.href = `mailto:${addr}`;
      }
    });
  }

  // 7. Quick Search / Command Palette (Ctrl+K or /)
  const dialog = document.getElementById('search-dialog');
  const openBtn = document.getElementById('search-open');
  const closeBtn = document.getElementById('search-close');
  const searchInput = document.getElementById('search-input');
  const resultsEl = document.getElementById('search-results');

  const buildSearchIndex = () => {
    const en = getLang() === 'en';
    const items = books.map((b, idx) => {
      const k = getBookKind(b);
      const kindBadge = k === 'nonfiksi'
        ? (en ? 'Book · Nonfiction' : 'Buku · Nonfiksi')
        : (en ? 'Book · Fiction' : 'Buku · Fiksi');
      const genre = en ? (b.genreEn || b.genre || b.theme) : (b.genre || b.theme);
      return {
        title: b.title,
        sub: genre,
        kind: kindBadge,
        keywords: `${b.title} ${b.genre || ''} ${b.genreEn || ''} ${b.description} ${b.descriptionEn || ''} buku ${k}`,
        action: () => {
          currentBookKind = 'all';
          kindFilterBtns.forEach((btn) => {
            const isAll = btn.dataset.bookKind === 'all';
            btn.classList.toggle('is-active', isAll);
            btn.setAttribute('aria-selected', String(isAll));
          });
          syncShelfVisibility();
          selectBook(idx);
          document.getElementById('literary')?.scrollIntoView({ behavior: 'smooth' });
        }
      };
    });

    items.push({
      title: en ? 'Articles Page (Fiction & Nonfiction)' : 'Halaman Artikel (Fiksi & Nonfiksi)',
      sub: en ? 'Social Humanities & Javanese-Sundanese Fiction' : 'Sosial Humaniora & Fiksi Jawa-Sunda',
      kind: en ? 'Page' : 'Halaman',
      keywords: 'artikel sosial humaniora sejarah budaya hukum tata negara htn jawa sunda folklor fiksi nonfiksi kajian tulisan',
      action: () => {
        location.href = `artikel/?lang=${getLang()}`;
      }
    });

    const education = [
      {
        title: 'Politeknik Negeri Malang',
        sub: en ? 'D4 Informatics Engineering (2025 - present)' : 'D4 Teknik Informatika (2025 - sekarang)',
        kind: en ? 'Education' : 'Pendidikan',
        keywords: 'politeknik negeri malang polinema d4 teknik informatika kuliah pendidikan',
        target: '#jejak'
      },
      {
        title: 'SMKS Trisakti Ngawi',
        sub: en ? 'Computer and Network Engineering (2022 - 2025)' : 'Teknik Komputer dan Jaringan (2022 - 2025)',
        kind: en ? 'Education' : 'Pendidikan',
        keywords: 'smks trisakti ngawi tkj komputer jaringan sekolah pendidikan',
        target: '#jejak'
      },
      {
        title: 'MTsN 2 Ngawi',
        sub: en ? 'Junior Secondary Education (2019 - 2022)' : 'Madrasah Tsanawiyah (2019 - 2022)',
        kind: en ? 'Education' : 'Pendidikan',
        keywords: 'mtsn 2 ngawi madrasah tsanawiyah smp sekolah pendidikan',
        target: '#jejak'
      },
      {
        title: 'SDN Beberan 1',
        sub: en ? 'Elementary School · Ciruas, Serang, Banten (2013 - 2019)' : 'Sekolah Dasar · Ciruas, Serang, Banten (2013 - 2019)',
        kind: en ? 'Education' : 'Pendidikan',
        keywords: 'sdn beberan 1 sd sekolah dasar ciruas serang banten pendidikan',
        target: '#jejak'
      },
      {
        title: en ? 'Awards & Honors (8 Gold Medals)' : 'Piagam & Penghargaan (8 Medali Emas A+)',
        sub: en ? 'FSBN, FASNAS, OSP, ISMO, OSPENAS, KSNHP (2026) & ONSB (2023)' : 'FSBN, FASNAS, OSP, ISMO, OSPENAS, KSNHP (2026) & ONSB (2023)',
        kind: en ? 'Awards' : 'Prestasi',
        keywords: 'piagam penghargaan prestasi medali emas olimpiade fsbn fasnas osp ismo ospenas ksnhp onsb fisika biologi bahasa inggris astronomi sosiologi',
        target: '#prestasi'
      },
      {
        title: en ? 'Contact & Direct Email' : 'Kontak & Email Langsung',
        sub: 'khoharrohman@gmail.com',
        kind: en ? 'Contact' : 'Kontak',
        keywords: 'kontak email surel pesan formulir hubungi ngawi',
        target: '#kontak'
      }
    ];

    education.forEach((r) => {
      items.push({
        title: r.title,
        sub: r.sub,
        kind: r.kind,
        keywords: `${r.title} ${r.sub} ${r.keywords}`,
        action: () => {
          document.querySelector(r.target)?.scrollIntoView({ behavior: 'smooth' });
        }
      });
    });
    return items;
  };

  let currentMatches = [];
  let focusIdx = 0;

  function renderSearch(query = '') {
    if (!resultsEl) return;
    const q = query.trim().toLowerCase();
    const all = buildSearchIndex();
    currentMatches = q
      ? all.filter((item) => item.keywords.toLowerCase().includes(q))
      : all;
    focusIdx = 0;
    resultsEl.innerHTML = '';

    if (!currentMatches.length) {
      const li = document.createElement('li');
      li.className = 'search-empty';
      li.textContent = getLang() === 'en' ? 'No matching entries found.' : 'Tidak ada hasil yang cocok.';
      resultsEl.appendChild(li);
      return;
    }

    currentMatches.forEach((item, idx) => {
      const li = document.createElement('li');
      li.setAttribute('role', 'option');
      const a = document.createElement('a');
      a.href = '#';
      a.className = `search-result-link${idx === 0 ? ' is-focused' : ''}`;
      const left = document.createElement('div');
      const t = document.createElement('span');
      t.className = 'search-result-title';
      t.textContent = item.title;
      const s = document.createElement('span');
      s.className = 'search-result-sub';
      s.textContent = item.sub;
      left.append(t, s);

      const badge = document.createElement('span');
      badge.className = 'search-result-kind';
      badge.textContent = item.kind;
      a.append(left, badge);

      a.addEventListener('click', (e) => {
        e.preventDefault();
        dialog?.close();
        item.action();
      });
      li.appendChild(a);
      resultsEl.appendChild(li);
    });
  }

  function updateFocusedOption() {
    if (!resultsEl) return;
    const links = Array.from(resultsEl.querySelectorAll('.search-result-link'));
    links.forEach((el, idx) => {
      const active = idx === focusIdx;
      el.classList.toggle('is-focused', active);
      if (active) el.scrollIntoView({ block: 'nearest' });
    });
  }

  function openSearch() {
    if (!dialog) return;
    renderSearch('');
    if (!dialog.open) dialog.showModal();
    if (searchInput) {
      searchInput.value = '';
      searchInput.focus();
    }
  }

  openBtn?.addEventListener('click', openSearch);
  closeBtn?.addEventListener('click', () => dialog?.close());
  dialog?.addEventListener('click', (e) => {
    if (e.target === dialog) dialog.close();
  });
  searchInput?.addEventListener('input', () => renderSearch(searchInput.value));
  searchInput?.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      dialog?.close();
      return;
    }
    if (!currentMatches.length) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      focusIdx = (focusIdx + 1) % currentMatches.length;
      updateFocusedOption();
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      focusIdx = (focusIdx - 1 + currentMatches.length) % currentMatches.length;
      updateFocusedOption();
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const chosen = currentMatches[focusIdx];
      if (chosen) {
        dialog?.close();
        chosen.action();
      }
    }
  });

  document.addEventListener('keydown', (e) => {
    const tag = document.activeElement?.tagName;
    const editable = tag === 'INPUT' || tag === 'TEXTAREA' || document.activeElement?.isContentEditable;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      openSearch();
    } else if (e.key === '/' && !editable && !dialog?.open) {
      e.preventDefault();
      openSearch();
    }
  });

  // 8. E-Piagam Lightbox Viewer
  const AWARDS = [
    {
      title: 'FSBN 2026 · Biologi',
      titleEn: 'FSBN 2026 · Biology',
      meta: 'Medali Emas (A+) · PON Indonesia · Perguruan Tinggi · 14 Jun 2026',
      metaEn: 'Gold Medal (A+) · PON Indonesia · University · Jun 14, 2026',
      src: 'piagam/fsbn-2026-biologi.webp'
    },
    {
      title: 'FASNAS 2026 · Bahasa Inggris',
      titleEn: 'FASNAS 2026 · English',
      meta: 'Medali Emas (A+) · PUSKANTARA · Perguruan Tinggi · 7 Jun 2026',
      metaEn: 'Gold Medal (A+) · PUSKANTARA · University · Jun 7, 2026',
      src: 'piagam/fasnas-2026-bahasa-inggris.webp'
    },
    {
      title: 'OSP 2026 · Bahasa Inggris',
      titleEn: 'OSP 2026 · English',
      meta: 'Medali Emas (A+) · PUSKANAS · Perguruan Tinggi · 31 Mei 2026',
      metaEn: 'Gold Medal (A+) · PUSKANAS · University · May 31, 2026',
      src: 'piagam/osp-2026-bahasa-inggris.webp'
    },
    {
      title: 'ISMO 2026 · Fisika',
      titleEn: 'ISMO 2026 · Physics',
      meta: 'Medali Emas (A+) · Braindicator Indonesia · Perguruan Tinggi · 31 Mei 2026',
      metaEn: 'Gold Medal (A+) · Braindicator Indonesia · University · May 31, 2026',
      src: 'piagam/ismo-2026-fisika.webp'
    },
    {
      title: 'OSPENAS 2026 · Fisika',
      titleEn: 'OSPENAS 2026 · Physics',
      meta: 'Medali Emas (A+) · PUSKANTARA · Perguruan Tinggi · 10 Mei 2026',
      metaEn: 'Gold Medal (A+) · PUSKANTARA · University · May 10, 2026',
      src: 'piagam/ospenas-2026-fisika.webp'
    },
    {
      title: 'KSNHP 2026 · Fisika',
      titleEn: 'KSNHP 2026 · Physics',
      meta: 'Medali Emas (A+) · Braindicator Indonesia · Perguruan Tinggi · 3 Mei 2026',
      metaEn: 'Gold Medal (A+) · Braindicator Indonesia · University · May 3, 2026',
      src: 'piagam/ksnhp-2026-fisika.webp'
    },
    {
      title: 'ONSB 2023 · Astronomi',
      titleEn: 'ONSB 2023 · Astronomy',
      meta: 'Medali Emas (A+) · Braindicator Indonesia · SMA/MA/SMK · 29 Jan 2023',
      metaEn: 'Gold Medal (A+) · Braindicator Indonesia · High School · Jan 29, 2023',
      src: 'piagam/onsb-2023-astronomi.webp'
    },
    {
      title: 'ONSB 2023 · Sosiologi',
      titleEn: 'ONSB 2023 · Sociology',
      meta: 'Medali Emas (A+) · Braindicator Indonesia · SMA/MA/SMK · 29 Jan 2023',
      metaEn: 'Gold Medal (A+) · Braindicator Indonesia · High School · Jan 29, 2023',
      src: 'piagam/onsb-2023-sosiologi.webp'
    }
  ];

  const piagamDialog = document.getElementById('piagam-dialog');
  let refreshPiagam = () => {};
  if (piagamDialog) {
    const pTitle = document.getElementById('piagam-title');
    const pMeta = document.getElementById('piagam-meta');
    const pCounter = document.getElementById('piagam-counter');
    const pImg = document.getElementById('piagam-img');
    const pClose = document.getElementById('piagam-close');
    const pPrev = document.getElementById('piagam-prev');
    const pNext = document.getElementById('piagam-next');
    let pIndex = 0;

    function renderPiagam(idx) {
      pIndex = (idx + AWARDS.length) % AWARDS.length;
      const item = AWARDS[pIndex];
      const en = getLang() === 'en';
      if (pCounter) pCounter.textContent = `${pad2(pIndex + 1)} / ${pad2(AWARDS.length)}`;
      if (pTitle) pTitle.textContent = en ? item.titleEn : item.title;
      if (pMeta) pMeta.textContent = en ? item.metaEn : item.meta;
      if (pImg) {
        pImg.src = item.src;
        pImg.alt = en ? `Certificate: ${item.titleEn}` : `E-Piagam: ${item.title}`;
      }
    }

    refreshPiagam = () => {
      if (piagamDialog.open) renderPiagam(pIndex);
    };

    document.querySelectorAll('.award-view-btn[data-award-idx]').forEach((btn) => {
      btn.addEventListener('click', () => {
        renderPiagam(Number(btn.dataset.awardIdx) || 0);
        if (typeof piagamDialog.showModal === 'function') piagamDialog.showModal();
      });
    });

    pPrev?.addEventListener('click', () => renderPiagam(pIndex - 1));
    pNext?.addEventListener('click', () => renderPiagam(pIndex + 1));
    pClose?.addEventListener('click', () => piagamDialog.close());
    piagamDialog.addEventListener('click', (e) => {
      if (e.target === piagamDialog) piagamDialog.close();
    });
    piagamDialog.addEventListener('contextmenu', (e) => e.preventDefault());
    piagamDialog.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowLeft') { e.preventDefault(); renderPiagam(pIndex - 1); }
      else if (e.key === 'ArrowRight') { e.preventDefault(); renderPiagam(pIndex + 1); }
    });
  }

  document.addEventListener('site:languagechange', () => {
    renderShelfTiles();
    syncShelfVisibility();
    refreshPiagam();
    if (dialog?.open) renderSearch(searchInput?.value || '');
  });
})();
