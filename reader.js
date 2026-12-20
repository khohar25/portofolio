const $ = (id) => document.getElementById(id);
const state = {
  pdf: null,
  page: 1,
  zoom: 'fit',
  text: false,
  expanded: false,
  ebookExpanded: false,
  render: null,
  queue: Promise.resolve(),
  chapter: 0,
  pageInChapter: 0,
  fontRem: 1.15,
  warmPaper: false,
};
let storageKey;
let chapterStorageKey;

const readerPhrases = {
  "Memuat buku…": "Loading book…",
  "Menyiapkan naskah": "Preparing the manuscript",
  "Memuat buku untuk dibaca di halaman ini.": "Loading the book for reading on this page.",
  "Tersedia untuk dibaca langsung di web": "Available to read directly on this site",
  "Edisi khusus web. Baca seluruh bab langsung melalui ruang baca di bawah ini.": "Web-exclusive edition. Read all chapters directly in the reading room below.",
  "Tersedia untuk dibaca": "Available to read",
  "Baca naskah langsung melalui pembaca di bawah ini.": "Read the manuscript using the reader below.",
  "Pembaca belum dapat dibuka": "The reader could not be opened",
  "Silakan coba lagi atau gunakan tautan Buka PDF.": "Please try again or use the Open PDF link.",
  "Naskah e-book gagal dimuat. Silakan muat ulang halaman.": "The e-book manuscript could not be loaded. Please reload the page.",
  "Pilih buku": "Choose a book",
  "Buku tidak ditemukan": "Book not found",
  "Daftar karya": "Published works",
  "Pilih salah satu judul pada daftar karya di bawah ini.": "Choose a title from the list below.",
  "Ruang baca": "Reading room",
  "Halaman belum dapat dimuat": "This page could not be loaded",
  "Silakan muat ulang halaman atau kembali ke daftar karya.": "Please reload the page or return to the list of published works.",
  "Baca daring": "Read online",
  "Naskah lengkap buku ini dapat dibaca secara daring melalui tautan di bawah ini.": "The full manuscript of this book can be read online through the link below.",
  "Fiksi": "Fiction",
  "Nonfiksi": "Nonfiction",
  "Naskah sedang disiapkan": "Manuscript in preparation",
  "Bab untuk edisi khusus web ini sedang disiapkan dan akan segera dimuat di halaman ini.": "Chapters for this web-exclusive edition are being prepared and will appear on this page soon.",
  "Eksklusif di Web (Tanpa Fizzo)": "Web Exclusive (Read on Site)",
  "Tersedia di Web & Fizzo": "Web & Fizzo Edition",
  "Halaman ini berupa gambar. Teks tidak tersedia.": "This page is an image. Text is not available.",
  "Halaman gagal ditampilkan. Coba halaman lain atau buka berkas PDF.": "This page could not be displayed. Try another page or open the PDF file.",
  "Keluar layar penuh": "Exit full screen",
  "Layar penuh": "Full screen",
  "Kertas Hangat": "Warm Paper",
  "Kertas Standar": "Standard Paper",
  "Awal buku": "Start of book",
  "Akhir buku": "End of book",
  "Catatan Fiksi": "Fiction Notice",
  "Konten buku dilindungi hak cipta · khoharrohman.my.id": "Book content is copyright protected · khoharrohman.my.id",
  "Tangkapan layar dan cetak dinonaktifkan untuk melindungi karya.": "Screenshots and printing are restricted to protect this work."
};

function english(text) {
  if (readerPhrases[text]) return readerPhrases[text];
  let match = /^Memuat halaman (\d+)…$/.exec(text);
  if (match) return `Loading page ${match[1]}…`;
  match = /^Halaman (\d+) dari (\d+)$/.exec(text);
  if (match) return `Page ${match[1]} of ${match[2]}`;
  match = /^Bab (\d+) dari (\d+)$/.exec(text);
  if (match) return `Chapter ${match[1]} of ${match[2]}`;
  match = /^(\d+) bab · (\d+) ilustrasi · ([\d.,]+) kata$/.exec(text);
  if (match) return `${match[1]} chapters · ${match[2]} illustrations · ${match[3]} words`;
  match = /^(\d+) bab · ([\d.,]+) kata$/.exec(text);
  if (match) return `${match[1]} chapters · ${match[2]} words`;
  match = /^Halaman (\d+) dari (\d+)\. Pilih Tampilan teks untuk membaca isi halaman dengan pembaca layar\.$/.exec(text);
  if (match) return `Page ${match[1]} of ${match[2]}. Select Text view to read this page with a screen reader.`;
  if (text.startsWith('Sampul ')) return 'Cover of ' + text.slice(7);
  return text.replace(' | Ruang Baca Khohar', ' | Khohar Reading Room');
}

function write(element, id, en = english(id)) {
  if (element) window.SiteLanguage.setText(element, id, en);
}
function writeAttribute(element, attribute, id) {
  if (!element) return;
  const key = attribute === 'aria-label' ? 'aria' : attribute;
  element.setAttribute(`data-${key}-id`, id);
  element.setAttribute(`data-${key}-en`, english(id));
  element.setAttribute(attribute, window.SiteLanguage.current === 'en' ? english(id) : id);
}

function message(title, text, titleEn, textEn) {
  write($('availability-title'), title, titleEn || english(title));
  write($('availability-message'), text, textEn || english(text));
}
function storedPage() {
  try { return Number(localStorage.getItem(storageKey)) || 1; } catch { return 1; }
}
function savePage() {
  try { localStorage.setItem(storageKey, String(state.page)); } catch { /* Optional storage */ }
}
function localFile(path) {
  const url = new URL(path, location.href);
  if (url.origin !== location.origin || !['http:', 'https:'].includes(url.protocol)) {
    throw new Error('Berkas harus berasal dari situs ini.');
  }
  return url.href;
}

function renderRunsInto(parent, payload) {
  if (payload && typeof payload.x === 'string') {
    parent.textContent = payload.x;
    return;
  }
  const runs = Array.isArray(payload?.r) ? payload.r : [];
  for (const seg of runs) {
    const text = String(seg[0] || '');
    const flag = Number(seg[1] || 0);
    if (!text) continue;
    if (flag === 0) {
      parent.appendChild(document.createTextNode(text));
    } else if (flag === 1) {
      const em = document.createElement('em');
      em.textContent = text;
      parent.appendChild(em);
    } else if (flag === 2) {
      const strong = document.createElement('strong');
      strong.textContent = text;
      parent.appendChild(strong);
    } else {
      const strong = document.createElement('strong');
      const em = document.createElement('em');
      em.textContent = text;
      strong.appendChild(em);
      parent.appendChild(strong);
    }
  }
}

function buildWatermarkDataUri(label, sublabel, isDark) {
  const fill = isDark ? 'rgba(244, 236, 220, 0.085)' : 'rgba(28, 24, 20, 0.075)';
  const safeLabel = String(label).replace(/[<>&'"]/g, '');
  const safeSub = String(sublabel).replace(/[<>&'"]/g, '');
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200" viewBox="0 0 320 200">` +
    `<g transform="rotate(-24 160 100)" font-family="Georgia,serif" text-anchor="middle" fill="${fill}">` +
    `<text x="160" y="92" font-size="13" font-weight="600" letter-spacing="1.2">${safeLabel}</text>` +
    `<text x="160" y="112" font-size="11" letter-spacing="0.8">${safeSub}</text>` +
    `</g></svg>`;
  return `url("data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}")`;
}

function enableReaderProtection(book, section, paper) {
  section.classList.add('is-protected');
  const shield = $('reader-shield');
  const resumeBtn = $('reader-shield-resume');
  const toast = $('protection-toast');
  const lightbox = $('figure-lightbox');
  let toastTimer;

  function showToast(idText) {
    if (!toast) return;
    write(toast, idText);
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, 2600);
  }

  function applyWatermarks() {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    const wmUrl = buildWatermarkDataUri(
      '© KHOHAR ROHMAN · KHOHARROHMAN.MY.ID',
      `${book.title} · Hak Cipta Dilindungi`,
      isDark
    );
    let paperWm = paper.querySelector(':scope > .ebook-wm-paper');
    if (!paperWm) {
      paperWm = document.createElement('div');
      paperWm.className = 'ebook-wm-layer ebook-wm-paper';
      paperWm.setAttribute('aria-hidden', 'true');
      paper.prepend(paperWm);
    }
    paperWm.style.backgroundImage = wmUrl;

    const figWmUrl = buildWatermarkDataUri(
      '© KHOHAR ROHMAN',
      'khoharrohman.my.id',
      true
    );
    section.querySelectorAll('.ebook-wm-figure').forEach((el) => {
      el.style.backgroundImage = figWmUrl;
    });
    if (lightbox) {
      lightbox.querySelectorAll('.ebook-wm-figure').forEach((el) => {
        el.style.backgroundImage = figWmUrl;
      });
    }
  }

  applyWatermarks();

  // Keep watermark synced with dark/light theme changes & resilient against removal
  const themeObserver = new MutationObserver(() => applyWatermarks());
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

  const paperObserver = new MutationObserver(() => {
    if (!paper.querySelector(':scope > .ebook-wm-paper')) applyWatermarks();
  });
  paperObserver.observe(paper, { childList: true });

  function activateShield(showModal = true) {
    section.classList.add('is-shielded');
    lightbox?.classList.add('is-shielded');
    if (showModal && shield) shield.hidden = false;
  }

  function deactivateShield() {
    section.classList.remove('is-shielded');
    lightbox?.classList.remove('is-shielded');
    if (shield) shield.hidden = true;
  }

  resumeBtn?.addEventListener('click', deactivateShield);

  // Anti-copy, anti-cut, anti-select, anti-drag, anti-contextmenu
  const blockEvent = (e) => {
    e.preventDefault();
    showToast('Konten buku dilindungi hak cipta · khoharrohman.my.id');
  };
  [section, lightbox].filter(Boolean).forEach((el) => {
    el.addEventListener('copy', blockEvent);
    el.addEventListener('cut', blockEvent);
    el.addEventListener('contextmenu', blockEvent);
    el.addEventListener('dragstart', (e) => e.preventDefault());
    el.addEventListener('selectstart', (e) => {
      if (!['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) e.preventDefault();
    });
  });

  // Intercept copy/print/save/source/screenshot shortcuts
  document.addEventListener('keydown', (e) => {
    if (section.hidden) return;
    const key = String(e.key || '').toLowerCase();
    const ctrlOrMeta = e.ctrlKey || e.metaKey;

    if (e.key === 'PrintScreen' || (e.metaKey && e.shiftKey && ['s', '3', '4', '5'].includes(key))) {
      e.preventDefault();
      activateShield(true);
      showToast('Tangkapan layar dan cetak dinonaktifkan untuk melindungi karya.');
      try { navigator.clipboard?.writeText?.('Hak Cipta Dilindungi · Khohar Muhamad Fatahurrohman (khoharrohman.my.id)'); } catch { /* Optional */ }
      return;
    }
    if (ctrlOrMeta && ['c', 'x', 'a', 's', 'p', 'u'].includes(key)) {
      e.preventDefault();
      if (key === 'p') activateShield(true);
      showToast('Konten buku dilindungi hak cipta · khoharrohman.my.id');
      return;
    }
    if (e.key === 'F12' || (ctrlOrMeta && e.shiftKey && ['i', 'j', 'c'].includes(key))) {
      e.preventDefault();
      showToast('Konten buku dilindungi hak cipta · khoharrohman.my.id');
    }
  }, true);

  document.addEventListener('keyup', (e) => {
    if (section.hidden) return;
    if (e.key === 'PrintScreen') {
      activateShield(true);
      showToast('Tangkapan layar dan cetak dinonaktifkan untuk melindungi karya.');
      try { navigator.clipboard?.writeText?.('Hak Cipta Dilindungi · Khohar Muhamad Fatahurrohman (khoharrohman.my.id)'); } catch { /* Optional */ }
    }
  }, true);

  // Blur content when browser window loses focus (e.g. Snipping Tool / screen-capture overlay)
  window.addEventListener('blur', () => {
    if (!section.hidden) activateShield(false);
  });
  window.addEventListener('focus', () => {
    if (shield && shield.hidden) deactivateShield();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && !section.hidden) activateShield(false);
    else if (!document.hidden && shield && shield.hidden) deactivateShield();
  });

  return { applyWatermarks };
}

function setupLightbox() {
  const dialog = $('figure-lightbox');
  const closeBtn = $('lightbox-close');
  const img = $('lightbox-img');
  const cap = $('lightbox-cap');
  if (!dialog || !img || !cap) return { open: () => {} };

  const close = () => {
    if (dialog.open) dialog.close();
  };
  closeBtn?.addEventListener('click', close);
  dialog.addEventListener('click', (e) => {
    if (e.target === dialog) close();
  });

  return {
    open(src, alt, caption) {
      img.src = src;
      img.alt = alt || caption || '';
      cap.textContent = caption || '';
      cap.hidden = !caption;
      if (typeof dialog.showModal === 'function') dialog.showModal();
    }
  };
}

// --- NATIVE WEB E-BOOK READER (MANIFEST OR INLINE CHAPTERS) ---
function openChapterReader(book, manifest = null) {
  const chapters = manifest?.chapters || book.chapters || [];
  if (!chapters.length) return;

  const section = $('chapter-reader');
  const select = $('chapter-select');
  const kicker = $('chapter-kicker');
  const heading = $('chapter-heading');
  const chapterHeader = $('chapter-header');
  const folioTop = $('book-folio-top');
  const folioBookTitle = $('folio-book-title');
  const folioChapterTitle = $('folio-chapter-title');
  const folioBottom = $('book-folio-bottom');
  const folioPageNumber = $('folio-page-number');
  const pageBadge = $('ebook-page-badge');
  const prose = $('chapter-prose');
  const prev = $('chapter-prev');
  const next = $('chapter-next');
  const prevTitle = $('chapter-prev-title');
  const nextTitle = $('chapter-next-title');
  const progress = $('chapter-progress');
  const progressBar = $('ebook-progress-bar');
  const paper = $('chapter-paper');
  const frontmatter = $('chapter-frontmatter');
  const partBanner = $('chapter-part-banner');
  const disclaimerEl = $('chapter-disclaimer');
  const tocToggle = $('toc-toggle');
  const tocOpenTop = $('open-toc-top');
  const tocPanel = $('toc-panel');
  const tocClose = $('toc-close');
  const tocGroups = $('toc-groups');
  const tocMeta = $('toc-panel-meta');
  const warmBtn = $('paper-tone-toggle');
  const fsBtn = $('ebook-fullscreen');
  const lightbox = setupLightbox();

  if (manifest?.subtitle && $('book-subtitle')) {
    $('book-subtitle').textContent = manifest.subtitle;
    $('book-subtitle').hidden = false;
  }

  const totalBookPages = Number(manifest?.totalPages || 0);
  const hasRealPagination = totalBookPages > 0 && chapters.every((c) => Number.isFinite(c.pageStart) && Number.isFinite(c.pageEnd));

  function blockWeight(blk) {
    if (blk.t === 'fig') return 560;
    if (blk.t === 'hr') return 80;
    if (blk.t === 'doc') {
      const len = (blk.lines || []).reduce((acc, l) => acc + (l.x ? l.x.length : (l.r || []).reduce((a, s) => a + s[0].length, 0)), 0);
      return Math.max(220, len + 120);
    }
    const len = blk.x ? blk.x.length : (blk.r || []).reduce((a, s) => a + s[0].length, 0);
    return Math.max(90, len + 45);
  }

  const chapterPagesCache = new Map();
  function getChapterPages(chIdx) {
    if (chapterPagesCache.has(chIdx)) return chapterPagesCache.get(chIdx);
    const ch = chapters[chIdx];
    const blocks = Array.isArray(ch.blocks) ? ch.blocks : [];
    if (!hasRealPagination || !blocks.length) {
      const single = [{ pageNum: ch.pageStart || (chIdx + 1), blocks }];
      chapterPagesCache.set(chIdx, single);
      return single;
    }
    const count = Math.max(1, ch.pageEnd - ch.pageStart + 1);
    const totalWeight = blocks.reduce((acc, b) => acc + blockWeight(b), 0);
    // First page holds chapter heading (~320 weight), so slightly less prose
    const pages = [];
    let cursor = 0;
    let remainingWeight = totalWeight;
    for (let p = 0; p < count; p++) {
      const pagesLeft = count - p;
      const blocksLeft = blocks.length - cursor;
      if (pagesLeft === 1 || blocksLeft <= 1) {
        pages.push({ pageNum: ch.pageStart + p, blocks: blocks.slice(cursor) });
        cursor = blocks.length;
        break;
      }
      const target = (remainingWeight / pagesLeft) * (p === 0 ? 0.84 : 1.0);
      const slice = [];
      let w = 0;
      const maxTake = blocks.length - cursor - (pagesLeft - 1);
      while (slice.length < maxTake) {
        const blk = blocks[cursor];
        const bw = blockWeight(blk);
        if (slice.length > 0 && w + bw > target * 1.18) break;
        slice.push(blk);
        w += bw;
        cursor += 1;
        remainingWeight -= bw;
        if (w >= target) break;
      }
      pages.push({ pageNum: ch.pageStart + p, blocks: slice });
    }
    chapterPagesCache.set(chIdx, pages);
    return pages;
  }

  chapterStorageKey = `khohar-chapter-pos:${book.slug}`;
  const params = new URLSearchParams(location.search);
  const requestedBab = params.get('bab');
  const requestedHal = Number(params.get('hal'));

  try {
    const rawPos = localStorage.getItem(chapterStorageKey);
    if (rawPos) {
      const parsed = JSON.parse(rawPos);
      if (Number.isFinite(parsed?.c) && parsed.c >= 0 && parsed.c < chapters.length) {
        state.chapter = parsed.c;
        const maxP = getChapterPages(state.chapter).length - 1;
        state.pageInChapter = Math.max(0, Math.min(maxP, Number(parsed?.p) || 0));
      }
    } else {
      const legacyChapter = Number(localStorage.getItem(`khohar-chapter:${book.slug}`));
      if (Number.isFinite(legacyChapter) && legacyChapter >= 0 && legacyChapter < chapters.length) {
        state.chapter = legacyChapter;
      }
    }
    const savedFont = Number(localStorage.getItem('khohar-reader-font'));
    if (savedFont >= 0.95 && savedFont <= 1.5) state.fontRem = savedFont;
    state.warmPaper = localStorage.getItem('khohar-reader-paper') === 'warm';
  } catch { /* Optional */ }

  if (requestedBab) {
    const byId = chapters.findIndex((c) => c.id === requestedBab || c.id === `bab-${requestedBab}`);
    const byNum = Number(requestedBab);
    if (byId >= 0) { state.chapter = byId; state.pageInChapter = 0; }
    else if (Number.isFinite(byNum) && byNum >= 1 && byNum <= chapters.length) { state.chapter = byNum - 1; state.pageInChapter = 0; }
  } else if (hasRealPagination && Number.isFinite(requestedHal) && requestedHal >= 1) {
    const idx = chapters.findIndex((c) => requestedHal >= c.pageStart && requestedHal <= c.pageEnd);
    if (idx >= 0) {
      state.chapter = idx;
      state.pageInChapter = Math.max(0, Math.min(getChapterPages(idx).length - 1, requestedHal - chapters[idx].pageStart));
    }
  }

  const applyFont = () => {
    paper.style.setProperty('--chapter-size', `${state.fontRem.toFixed(2)}rem`);
    try { localStorage.setItem('khohar-reader-font', String(state.fontRem)); } catch { /* Optional */ }
  };
  applyFont();

  const applyPaperTone = () => {
    section.dataset.paper = state.warmPaper ? 'warm' : 'default';
    if (warmBtn) {
      warmBtn.setAttribute('aria-pressed', String(state.warmPaper));
      write(warmBtn, state.warmPaper ? 'Kertas Standar' : 'Kertas Hangat');
    }
    try { localStorage.setItem('khohar-reader-paper', state.warmPaper ? 'warm' : 'default'); } catch { /* Optional */ }
  };
  applyPaperTone();

  // Build grouped select + TOC drawer
  select.innerHTML = '';
  const groupsOrder = [];
  const groupsMap = new Map();
  chapters.forEach((ch, idx) => {
    const g = ch.group || '';
    if (!groupsMap.has(g)) {
      groupsMap.set(g, []);
      groupsOrder.push(g);
    }
    groupsMap.get(g).push({ ch, idx });
  });

  const hasGroups = groupsOrder.some((g) => Boolean(g));
  groupsOrder.forEach((g) => {
    const container = hasGroups && g ? document.createElement('optgroup') : select;
    if (container !== select) {
      container.label = g;
      select.appendChild(container);
    }
    groupsMap.get(g).forEach(({ ch, idx }) => {
      const opt = document.createElement('option');
      opt.value = String(idx);
      opt.textContent = ch.tocTitle || ch.title || `Bab ${idx + 1}`;
      container.appendChild(opt);
    });
  });

  if (tocMeta && manifest) {
    const wordsFmt = Number(manifest.totalWords || 0).toLocaleString('id-ID');
    const idMeta = hasRealPagination
      ? `${totalBookPages} halaman · ${manifest.totalChapters} bab · ${manifest.totalIllustrations} ilustrasi · ${wordsFmt} kata`
      : (manifest.totalIllustrations
        ? `${manifest.totalChapters} bab · ${manifest.totalIllustrations} ilustrasi · ${wordsFmt} kata`
        : `${manifest.totalChapters} bab · ${wordsFmt} kata`);
    const enMeta = hasRealPagination
      ? `${totalBookPages} pages · ${manifest.totalChapters} chapters · ${manifest.totalIllustrations} illustrations · ${wordsFmt} words`
      : english(idMeta);
    write(tocMeta, idMeta, enMeta);
  }

  const tocButtons = [];
  if (tocGroups) {
    tocGroups.innerHTML = '';
    groupsOrder.forEach((g) => {
      const wrap = document.createElement('div');
      wrap.className = 'toc-group';
      if (g) {
        const h4 = document.createElement('h4');
        h4.className = 'toc-group-title';
        h4.textContent = g;
        wrap.appendChild(h4);
      }
      const list = document.createElement('ul');
      list.className = 'toc-list';
      groupsMap.get(g).forEach(({ ch, idx }) => {
        const li = document.createElement('li');
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'toc-item-btn';
        btn.dataset.index = String(idx);
        const label = document.createElement('span');
        label.className = 'toc-item-label';
        label.textContent = ch.tocTitle || ch.title || `Bab ${idx + 1}`;
        btn.appendChild(label);
        if (hasRealPagination && ch.pageStart) {
          const pg = document.createElement('span');
          pg.className = 'toc-item-meta';
          write(pg, `Hal. ${ch.pageStart}`, `p. ${ch.pageStart}`);
          btn.appendChild(pg);
        } else if (ch.readMinutes) {
          const mins = document.createElement('span');
          mins.className = 'toc-item-meta';
          write(mins, `${ch.readMinutes} mnt`, `${ch.readMinutes} min`);
          btn.appendChild(mins);
        }
        btn.addEventListener('click', () => {
          turnToPosition(idx, 0, true);
          setTocOpen(false);
        });
        li.appendChild(btn);
        list.appendChild(li);
        tocButtons.push(btn);
      });
      wrap.appendChild(list);
      tocGroups.appendChild(wrap);
    });
  }

  function setTocOpen(open) {
    if (!tocPanel) return;
    tocPanel.hidden = !open;
    tocToggle?.setAttribute('aria-expanded', String(open));
  }

  tocToggle?.addEventListener('click', () => setTocOpen(tocPanel.hidden));
  tocClose?.addEventListener('click', () => setTocOpen(false));
  tocOpenTop?.addEventListener('click', () => {
    setTocOpen(true);
    section.scrollIntoView({ behavior: 'smooth' });
  });

  function updateReadingBar() {
    if (!progressBar) return;
    if (hasRealPagination) {
      const pages = getChapterPages(state.chapter);
      const curPage = pages[state.pageInChapter]?.pageNum || chapters[state.chapter].pageStart || 1;
      const pct = Math.min(100, Math.max(1, (curPage / totalBookPages) * 100));
      progressBar.style.width = `${pct.toFixed(1)}%`;
      return;
    }
    const base = ((state.chapter) / Math.max(1, chapters.length)) * 100;
    const rect = paper.getBoundingClientRect();
    const viewH = window.innerHeight || 800;
    const totalScroll = Math.max(1, rect.height - viewH * 0.55);
    const scrolled = Math.min(totalScroll, Math.max(0, -rect.top + viewH * 0.2));
    const within = (scrolled / totalScroll) * (100 / Math.max(1, chapters.length));
    progressBar.style.width = `${Math.min(100, Math.max(2, base + within)).toFixed(1)}%`;
  }
  window.addEventListener('scroll', updateReadingBar, { passive: true });

  function renderChapter(index, scrollUp = false, pageIndex = 0) {
    state.chapter = Math.max(0, Math.min(chapters.length - 1, index));
    const ch = chapters[state.chapter];
    const pages = getChapterPages(state.chapter);
    state.pageInChapter = Math.max(0, Math.min(pages.length - 1, pageIndex));
    const currentPageObj = pages[state.pageInChapter];
    const currentPageNum = currentPageObj?.pageNum || ch.pageStart || (state.chapter + 1);
    const isFirstPageOfChapter = state.pageInChapter === 0;
    const isLastPageOfBook = state.chapter === chapters.length - 1 && state.pageInChapter === pages.length - 1;
    const isFirstPageOfBook = state.chapter === 0 && state.pageInChapter === 0;

    select.value = String(state.chapter);

    // Highlight active TOC item
    tocButtons.forEach((btn) => {
      const active = Number(btn.dataset.index) === state.chapter;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-current', active ? 'true' : 'false');
    });

    // Running book folio header on pages 2+ of a chapter
    if (folioTop) {
      if (hasRealPagination && !isFirstPageOfChapter) {
        if (folioBookTitle) folioBookTitle.textContent = book.title;
        if (folioChapterTitle) folioChapterTitle.textContent = ch.tocTitle || ch.title || '';
        folioTop.hidden = false;
      } else {
        folioTop.hidden = true;
      }
    }

    // Frontmatter on chapter 0, page 0 (epigraph if present)
    if (frontmatter) {
      if (isFirstPageOfBook && manifest?.epigraph?.quote) {
        frontmatter.innerHTML = '';
        const bq = document.createElement('blockquote');
        bq.className = 'ebook-epigraph';
        const p = document.createElement('p');
        p.textContent = manifest.epigraph.quote;
        bq.appendChild(p);
        if (manifest.epigraph.source) {
          const cite = document.createElement('cite');
          cite.textContent = manifest.epigraph.source;
          bq.appendChild(cite);
        }
        frontmatter.appendChild(bq);
        frontmatter.hidden = false;
      } else {
        frontmatter.hidden = true;
        frontmatter.innerHTML = '';
      }
    }

    // Part / Babak banner only on first page of chapter
    if (partBanner) {
      if (isFirstPageOfChapter && ch.part && (ch.part.label || ch.part.title)) {
        partBanner.innerHTML = '';
        if (ch.part.label) {
          const lbl = document.createElement('span');
          lbl.className = 'part-label';
          lbl.textContent = ch.part.label;
          partBanner.appendChild(lbl);
        }
        if (ch.part.title) {
          const ttl = document.createElement('strong');
          ttl.className = 'part-title';
          ttl.textContent = ch.part.title;
          partBanner.appendChild(ttl);
        }
        partBanner.hidden = false;
      } else {
        partBanner.hidden = true;
        partBanner.innerHTML = '';
      }
    }

    if (chapterHeader) chapterHeader.hidden = hasRealPagination && !isFirstPageOfChapter;

    const rangeId = hasRealPagination ? ` · Hal. ${ch.pageStart}–${ch.pageEnd}` : '';
    const rangeEn = hasRealPagination ? ` · pp. ${ch.pageStart}–${ch.pageEnd}` : '';
    const kickerId = ch.kicker
      ? (ch.readMinutes ? `${ch.kicker}${rangeId.replace('–', '-')} · ${ch.readMinutes} mnt baca` : `${ch.kicker}${rangeId.replace('–', '-')}`)
      : `Bab ${state.chapter + 1} dari ${chapters.length}`;
    const kickerEn = ch.kicker
      ? (ch.readMinutes ? `${ch.kicker}${rangeEn.replace('–', '-')} · ${ch.readMinutes} min read` : `${ch.kicker}${rangeEn.replace('–', '-')}`)
      : `Chapter ${state.chapter + 1} of ${chapters.length}`;
    write(kicker, kickerId, kickerEn);
    heading.textContent = ch.title || `Bab ${state.chapter + 1}`;

    prose.innerHTML = '';
    const activeBlocks = currentPageObj?.blocks || [];
    if (activeBlocks.length) {
      const frag = document.createDocumentFragment();
      for (const blk of activeBlocks) {
        if (blk.t === 'p') {
          const p = document.createElement('p');
          renderRunsInto(p, blk);
          frag.appendChild(p);
        } else if (blk.t === 'hr') {
          const div = document.createElement('div');
          div.className = 'ebook-scene-break';
          div.setAttribute('aria-hidden', 'true');
          div.innerHTML = '<span>&bull;</span><span>&bull;</span><span>&bull;</span>';
          frag.appendChild(div);
        } else if (blk.t === 'doc') {
          const aside = document.createElement('aside');
          aside.className = 'ebook-doc';
          for (const line of blk.lines || []) {
            const p = document.createElement('p');
            renderRunsInto(p, line);
            aside.appendChild(p);
          }
          frag.appendChild(aside);
        } else if (blk.t === 'fig' && blk.src) {
          const figure = document.createElement('figure');
          figure.className = 'ebook-figure';
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'ebook-figure-btn';
          btn.setAttribute('aria-label', blk.alt || blk.cap || 'Perbesar ilustrasi');
          const img = document.createElement('img');
          const resolvedSrc = localFile(blk.src);
          img.src = resolvedSrc;
          img.alt = blk.alt || blk.cap || '';
          if (blk.w) img.width = blk.w;
          if (blk.h) img.height = blk.h;
          img.loading = 'lazy';
          img.decoding = 'async';
          img.draggable = false;
          btn.appendChild(img);
          const figWm = document.createElement('div');
          figWm.className = 'ebook-wm-layer ebook-wm-figure';
          figWm.setAttribute('aria-hidden', 'true');
          btn.appendChild(figWm);
          btn.addEventListener('click', () => lightbox.open(resolvedSrc, img.alt, blk.cap || ''));
          figure.appendChild(btn);
          if (blk.cap) {
            const figcap = document.createElement('figcaption');
            figcap.textContent = blk.cap;
            figure.appendChild(figcap);
          }
          frag.appendChild(figure);
        }
      }
      prose.appendChild(frag);
    } else {
      const paras = Array.isArray(ch.paragraphs) ? ch.paragraphs : String(ch.content || '').split(/\n\s*\n/);
      paras.forEach((pText) => {
        const clean = String(pText).trim();
        if (!clean) return;
        const p = document.createElement('p');
        p.textContent = clean;
        prose.appendChild(p);
      });
    }

    // Disclaimer on very first and very last page of book
    if (disclaimerEl) {
      if (manifest?.disclaimer && (isFirstPageOfBook || isLastPageOfBook)) {
        disclaimerEl.innerHTML = '';
        const strong = document.createElement('strong');
        write(strong, 'Catatan Fiksi');
        const p = document.createElement('p');
        p.textContent = manifest.disclaimer;
        disclaimerEl.append(strong, p);
        disclaimerEl.hidden = false;
      } else {
        disclaimerEl.hidden = true;
        disclaimerEl.innerHTML = '';
      }
    }

    // Book folio page number at bottom of paper + toolbar badge
    if (folioBottom && folioPageNumber && hasRealPagination) {
      write(folioPageNumber, `Halaman ${currentPageNum} dari ${totalBookPages}`, `Page ${currentPageNum} of ${totalBookPages}`);
      folioBottom.hidden = false;
    } else if (folioBottom) {
      folioBottom.hidden = true;
    }
    if (pageBadge && hasRealPagination) {
      write(pageBadge, `Hal. ${currentPageNum} / ${totalBookPages}`, `p. ${currentPageNum} / ${totalBookPages}`);
      pageBadge.hidden = false;
    }

    prev.disabled = isFirstPageOfBook;
    next.disabled = isLastPageOfBook;
    if (prevTitle) {
      if (isFirstPageOfBook) {
        write(prevTitle, 'Awal buku');
      } else if (hasRealPagination && state.pageInChapter > 0) {
        const prevPg = pages[state.pageInChapter - 1].pageNum;
        write(prevTitle, `Halaman ${prevPg}`, `Page ${prevPg}`);
      } else {
        const prevCh = chapters[state.chapter - 1];
        const prevPg = prevCh.pageEnd || '';
        prevTitle.textContent = prevPg ? `${prevCh.kicker} · Hal. ${prevPg}` : (prevCh.tocTitle || prevCh.title || '');
      }
    }
    if (nextTitle) {
      if (isLastPageOfBook) {
        write(nextTitle, 'Akhir buku');
      } else if (hasRealPagination && state.pageInChapter < pages.length - 1) {
        const nextPg = pages[state.pageInChapter + 1].pageNum;
        write(nextTitle, `Halaman ${nextPg}`, `Page ${nextPg}`);
      } else {
        const nextCh = chapters[state.chapter + 1];
        const nextPg = nextCh.pageStart || '';
        nextTitle.textContent = nextPg ? `${nextCh.kicker} · Hal. ${nextPg}` : (nextCh.tocTitle || nextCh.title || '');
      }
    }

    if (hasRealPagination) {
      write(progress, `Hal. ${currentPageNum} dari ${totalBookPages} · Bab ${state.chapter + 1}/${chapters.length}`, `Page ${currentPageNum} of ${totalBookPages} · Ch. ${state.chapter + 1}/${chapters.length}`);
    } else {
      write(progress, `Bab ${state.chapter + 1} dari ${chapters.length}`);
    }
    try { localStorage.setItem(chapterStorageKey, JSON.stringify({ c: state.chapter, p: state.pageInChapter })); } catch { /* Optional */ }
    if (typeof protection !== 'undefined') protection.applyWatermarks();
    updateReadingBar();
    if (scrollUp) section.scrollIntoView({ behavior: 'smooth' });
  }

  let isTurning = false;
  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const turnClasses = ['is-turning-out-next', 'is-turning-in-next', 'is-turning-out-prev', 'is-turning-in-prev'];

  function turnToPosition(targetChapter, targetPage = 0, scrollUp = true) {
    const c = Math.max(0, Math.min(chapters.length - 1, targetChapter));
    const maxP = getChapterPages(c).length - 1;
    const p = Math.max(0, Math.min(maxP, targetPage));
    if ((c === state.chapter && p === state.pageInChapter) || isTurning) return;
    const isForward = c > state.chapter || (c === state.chapter && p > state.pageInChapter);
    const dir = isForward ? 'next' : 'prev';

    if (reducedMotion) {
      renderChapter(c, scrollUp, p);
      return;
    }

    isTurning = true;
    paper.classList.remove(...turnClasses);
    void paper.offsetWidth;
    paper.classList.add(`is-turning-out-${dir}`);

    setTimeout(() => {
      renderChapter(c, scrollUp, p);
      paper.classList.remove(...turnClasses);
      void paper.offsetWidth;
      paper.classList.add(`is-turning-in-${dir}`);
      setTimeout(() => {
        paper.classList.remove(...turnClasses);
        isTurning = false;
      }, 360);
    }, 190);
  }

  function stepPage(delta) {
    const pages = getChapterPages(state.chapter);
    if (delta > 0) {
      if (state.pageInChapter < pages.length - 1) {
        turnToPosition(state.chapter, state.pageInChapter + 1, true);
      } else if (state.chapter < chapters.length - 1) {
        turnToPosition(state.chapter + 1, 0, true);
      }
    } else if (delta < 0) {
      if (state.pageInChapter > 0) {
        turnToPosition(state.chapter, state.pageInChapter - 1, true);
      } else if (state.chapter > 0) {
        const prevPages = getChapterPages(state.chapter - 1);
        turnToPosition(state.chapter - 1, prevPages.length - 1, true);
      }
    }
  }

  select.addEventListener('change', () => turnToPosition(Number(select.value), 0, true));
  prev.addEventListener('click', () => stepPage(-1));
  next.addEventListener('click', () => stepPage(1));

  // Click outer left/right edge of the book paper to turn pages like a physical book
  paper.addEventListener('click', (e) => {
    if (e.target.closest('button, a, figure, img')) return;
    const rect = paper.getBoundingClientRect();
    const relX = (e.clientX - rect.left) / Math.max(1, rect.width);
    if (relX <= 0.12) {
      stepPage(-1);
    } else if (relX >= 0.88) {
      stepPage(1);
    }
  });

  // Touch swipe left/right to turn pages on mobile
  let touchStartX = 0;
  let touchStartY = 0;
  paper.addEventListener('touchstart', (e) => {
    if (e.touches.length !== 1) return;
    touchStartX = e.touches[0].clientX;
    touchStartY = e.touches[0].clientY;
  }, { passive: true });
  paper.addEventListener('touchend', (e) => {
    if (!e.changedTouches.length) return;
    const dx = e.changedTouches[0].clientX - touchStartX;
    const dy = e.changedTouches[0].clientY - touchStartY;
    if (Math.abs(dx) > 65 && Math.abs(dx) > Math.abs(dy) * 1.4) {
      if (dx < 0) stepPage(1);
      else if (dx > 0) stepPage(-1);
    }
  }, { passive: true });

  $('font-smaller')?.addEventListener('click', () => { state.fontRem = Math.max(0.95, state.fontRem - 0.08); applyFont(); });
  $('font-reset')?.addEventListener('click', () => { state.fontRem = 1.15; applyFont(); });
  $('font-larger')?.addEventListener('click', () => { state.fontRem = Math.min(1.45, state.fontRem + 0.08); applyFont(); });
  warmBtn?.addEventListener('click', () => { state.warmPaper = !state.warmPaper; applyPaperTone(); });

  function setEbookExpanded(expanded) {
    state.ebookExpanded = expanded;
    section.classList.toggle('is-expanded', expanded);
    document.body.classList.toggle('reader-open', expanded);
    if (fsBtn) write(fsBtn, expanded ? 'Keluar layar penuh' : 'Layar penuh');
  }
  fsBtn?.addEventListener('click', async () => {
    if (state.ebookExpanded) { setEbookExpanded(false); return; }
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await section.requestFullscreen();
    } catch { setEbookExpanded(true); }
  });
  document.addEventListener('fullscreenchange', () => {
    if (fsBtn) write(fsBtn, document.fullscreenElement === section ? 'Keluar layar penuh' : 'Layar penuh');
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      if (tocPanel && !tocPanel.hidden) setTocOpen(false);
      if (state.ebookExpanded) setEbookExpanded(false);
    }
    if (['INPUT', 'SELECT', 'TEXTAREA', 'BUTTON'].includes(event.target.tagName) || event.altKey || event.ctrlKey || event.metaKey) return;
    if (section.hidden) return;
    if (event.key === 'ArrowLeft') {
      event.preventDefault();
      stepPage(-1);
    } else if (event.key === 'ArrowRight') {
      event.preventDefault();
      stepPage(1);
    }
  });

  const protection = enableReaderProtection(book, section, paper);
  renderChapter(state.chapter, false, state.pageInChapter);
  protection.applyWatermarks();
  section.hidden = false;
  if ($('start-chapter-reading')) $('start-chapter-reading').hidden = false;
  if (tocOpenTop) tocOpenTop.hidden = false;
  $('fizzo-link')?.classList.remove('primary');

  if (manifest) {
    const wordsFmt = Number(manifest.totalWords || 0).toLocaleString('id-ID');
    const idSummary = hasRealPagination
      ? `Edisi web lengkap (${totalBookPages} halaman, ${manifest.totalChapters} bab, ${manifest.totalIllustrations} ilustrasi, ${wordsFmt} kata). Posisi halaman tersimpan otomatis di peramban ini.`
      : (manifest.totalIllustrations
        ? `Edisi web lengkap (${manifest.totalChapters} bab, ${manifest.totalIllustrations} ilustrasi, ${wordsFmt} kata). Posisi baca tersimpan otomatis di peramban ini.`
        : `Edisi web lengkap (${manifest.totalChapters} bab, ${wordsFmt} kata). Posisi baca tersimpan otomatis di peramban ini.`);
    const enSummary = hasRealPagination
      ? `Complete web edition (${totalBookPages} pages, ${manifest.totalChapters} chapters, ${manifest.totalIllustrations} illustrations, ${wordsFmt} words). Page position is saved automatically in this browser.`
      : (manifest.totalIllustrations
        ? `Complete web edition (${manifest.totalChapters} chapters, ${manifest.totalIllustrations} illustrations, ${wordsFmt} words). Reading position is saved automatically in this browser.`
        : `Complete web edition (${manifest.totalChapters} chapters, ${wordsFmt} words). Reading position is saved automatically in this browser.`);
    message('Tersedia untuk dibaca langsung di web', idSummary, 'Available to read directly on this site', enSummary);
  } else {
    message('Tersedia untuk dibaca langsung di web', 'Edisi khusus web. Baca seluruh bab langsung melalui ruang baca di bawah ini.');
  }
}

// --- PDF READER ---
function syncNavigation() {
  $('previous').disabled = state.page <= 1;
  $('next').disabled = state.page >= state.pdf.numPages;
  $('page-total').textContent = `/ ${state.pdf.numPages}`;
}
async function renderPage() {
  const pageNumber = state.page;
  const page = await state.pdf.getPage(pageNumber);
  const canvas = $('pdf-canvas');
  const stage = $('page-stage');
  stage.setAttribute('aria-busy', 'true');
  write($('reader-status'), `Memuat halaman ${pageNumber}…`);
  syncNavigation();
  try {
    const text = await page.getTextContent();
    const pageText = text.items.map((item) => item.str + (item.hasEOL ? '\n' : ' ')).join('');
    if (pageText.trim()) {
      $('page-text').removeAttribute('data-id');
      $('page-text').removeAttribute('data-en');
      $('page-text').textContent = pageText;
    } else write($('page-text'), 'Halaman ini berupa gambar. Teks tidak tersedia.');
    const base = page.getViewport({ scale: 1 });
    const padding = parseFloat(getComputedStyle(stage).paddingLeft) + parseFloat(getComputedStyle(stage).paddingRight);
    const fit = Math.max(0.1, (stage.clientWidth - padding) / base.width);
    const scale = state.zoom === 'fit' ? Math.min(fit, 1.5) : Number(state.zoom);
    const viewport = page.getViewport({ scale });
    const density = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.floor(viewport.width * density);
    canvas.height = Math.floor(viewport.height * density);
    canvas.style.width = `${Math.floor(viewport.width)}px`;
    canvas.style.height = `${Math.floor(viewport.height)}px`;
    writeAttribute(canvas, 'aria-label', `Halaman ${pageNumber} dari ${state.pdf.numPages}. Pilih Tampilan teks untuk membaca isi halaman dengan pembaca layar.`);
    state.render = page.render({ canvasContext: canvas.getContext('2d'), viewport, transform: density === 1 ? null : [density, 0, 0, density, 0, 0] });
    await state.render.promise;
    write($('reader-status'), `Halaman ${pageNumber} dari ${state.pdf.numPages}`);
    savePage();
  } catch (error) {
    write($('reader-status'), 'Halaman gagal ditampilkan. Coba halaman lain atau buka berkas PDF.');
    console.error('PDF page render failed:', error);
  } finally { stage.setAttribute('aria-busy', 'false'); state.render = null; }
}
function queueRender() {
  state.queue = state.queue.catch(() => {}).then(renderPage);
  return state.queue;
}
function goToPage(number) {
  if (!state.pdf || !Number.isFinite(number)) return;
  state.page = Math.max(1, Math.min(state.pdf.numPages, Math.trunc(number)));
  $('page-number').value = state.page;
  return queueRender();
}
function setupControls() {
  $('previous').addEventListener('click', () => goToPage(state.page - 1));
  $('next').addEventListener('click', () => goToPage(state.page + 1));
  $('page-form').addEventListener('submit', (event) => { event.preventDefault(); goToPage(Number($('page-number').value)); });
  $('zoom').addEventListener('change', () => { state.zoom = $('zoom').value; queueRender(); });
  $('text-toggle').addEventListener('click', () => {
    state.text = !state.text;
    $('pdf-canvas').hidden = state.text;
    $('page-text').hidden = !state.text;
    $('text-toggle').setAttribute('aria-pressed', String(state.text));
  });
  function setExpanded(expanded) {
    state.expanded = expanded;
    $('reader').classList.toggle('is-expanded', expanded);
    document.body.classList.toggle('reader-open', expanded);
    write($('fullscreen'), expanded ? 'Keluar layar penuh' : 'Layar penuh');
    queueRender();
  }
  $('fullscreen').addEventListener('click', async () => {
    if (state.expanded) { setExpanded(false); return; }
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await $('reader').requestFullscreen();
    } catch { setExpanded(true); }
  });
  document.addEventListener('fullscreenchange', () => {
    write($('fullscreen'), document.fullscreenElement ? 'Keluar layar penuh' : 'Layar penuh');
    queueRender();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && state.expanded) setExpanded(false);
  });
  $('reader').addEventListener('keydown', (event) => {
    if (['INPUT','SELECT','TEXTAREA','BUTTON'].includes(event.target.tagName) || event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      goToPage(state.page + (event.key === 'ArrowRight' ? 1 : -1));
    }
  });
  let resizeTimer;
  let lastWidth = $('page-stage').clientWidth;
  const observer = new ResizeObserver((entries) => {
    const width = entries[0].contentRect.width;
    if (Math.abs(width - lastWidth) < 1) return;
    lastWidth = width;
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { if (state.zoom === 'fit') queueRender(); }, 180);
  });
  observer.observe($('page-stage'));
}
async function openPdf(book) {
  const pdfUrl = localFile(book.pdfUrl);
  $('pdf-link').href = pdfUrl;
  $('pdf-link').hidden = false;
  message('Menyiapkan naskah', 'Memuat buku untuk dibaca di halaman ini.');
  try {
    const pdfjs = await import('./vendor/pdfjs/build/pdf.mjs');
    pdfjs.GlobalWorkerOptions.workerSrc = new URL('./vendor/pdfjs/build/pdf.worker.mjs', import.meta.url).href;
    state.pdf = await pdfjs.getDocument({ url: pdfUrl, cMapUrl: new URL('./vendor/pdfjs/cmaps/', import.meta.url).href, cMapPacked: true, standardFontDataUrl: new URL('./vendor/pdfjs/standard_fonts/', import.meta.url).href, wasmUrl: new URL('./vendor/pdfjs/wasm/', import.meta.url).href, isEvalSupported: false }).promise;
    storageKey = `khohar-reader:${book.slug}:${book.pdfUrl}`;
    state.page = Math.max(1, Math.min(state.pdf.numPages, storedPage()));
    $('page-number').max = state.pdf.numPages;
    $('page-number').value = state.page;
    $('reader-title').textContent = book.title;
    $('reader').hidden = false;
    setupControls();
    await queueRender();
    message('Tersedia untuk dibaca', 'Baca naskah langsung melalui pembaca di bawah ini.');
    $('start-reading').hidden = false;
    $('fizzo-link').classList.remove('primary');
  } catch (error) {
    $('reader').hidden = true;
    message('Pembaca belum dapat dibuka', 'Silakan coba lagi atau gunakan tautan Buka PDF.');
    console.error('PDF load failed:', error);
  }
}

async function init() {
  try {
    const response = await fetch('./buku.json', { cache: 'no-cache' });
    if (!response.ok) throw new Error('Book list unavailable');
    const books = await response.json();
    const slug = new URLSearchParams(location.search).get('buku');
    const book = books.find((entry) => entry.slug === slug);
    for (const entry of books.filter((entry) => entry.slug !== slug)) {
      const link = document.createElement('a');
      link.href = `baca.html?buku=${encodeURIComponent(entry.slug)}`;
      link.textContent = entry.title;
      $('other-books').append(link);
    }
    window.SiteLanguage.translate($('other-books'));
    if (!book) {
      write($('book-title'), 'Pilih buku');
      message(slug ? 'Buku tidak ditemukan' : 'Daftar karya', 'Pilih salah satu judul pada daftar karya di bawah ini.');
      document.querySelector('.cover-frame').hidden = true;
      return;
    }

    const isNonfiksi = String(book.kind || 'fiksi').toLowerCase() === 'nonfiksi';
    const kindPill = $('book-kind-pill');
    if (kindPill) {
      kindPill.className = `kind-pill ${isNonfiksi ? 'kind-nonfiksi' : 'kind-fiksi'}`;
      write(kindPill, isNonfiksi ? 'Nonfiksi' : 'Fiksi');
    }

    const hasManifest = Boolean(book.bookDataUrl);
    const hasChapters = Array.isArray(book.chapters) && book.chapters.length > 0;
    const hasPdf = Boolean(book.pdfUrl);
    const edition = book.edition || ((hasManifest || hasChapters || hasPdf) && !book.fizzoUrl ? 'web' : 'fizzo');
    const editionPill = $('book-edition-pill');
    if (editionPill) {
      editionPill.hidden = false;
      editionPill.classList.toggle('is-web', edition === 'web');
      if (edition === 'web') write(editionPill, 'Eksklusif di Web (Tanpa Fizzo)');
      else if (edition === 'hybrid' || ((hasManifest || hasChapters || hasPdf) && book.fizzoUrl)) write(editionPill, 'Tersedia di Web & Fizzo');
      else write(editionPill, 'Edisi Fizzo Novel');
    }

    write(document.querySelector('title'), `${book.title} | Ruang Baca Khohar`);
    write($('book-title'), book.title);
    $('book-author').textContent = book.author;
    write($('book-theme'), book.theme, book.themeEn || book.theme);
    write($('book-description'), book.description, book.descriptionEn || book.description);
    $('book-cover').src = localFile(book.cover);
    writeAttribute($('book-cover'), 'alt', `Sampul ${book.title}`);
    $('book-cover').hidden = false;

    if (book.fizzoUrl && edition !== 'web') {
      const fizzo = new URL(book.fizzoUrl);
      if (fizzo.protocol === 'https:' && ['www.fizzo.org', 'fizzo.org'].includes(fizzo.hostname)) {
        $('fizzo-link').href = fizzo.href;
        $('fizzo-link').hidden = false;
      }
    }

    if (hasManifest) {
      message('Menyiapkan naskah', 'Memuat buku untuk dibaca di halaman ini.');
      try {
        const manifestRes = await fetch(localFile(book.bookDataUrl), { cache: 'no-cache' });
        if (!manifestRes.ok) throw new Error('Manifest unavailable');
        const manifest = await manifestRes.json();
        openChapterReader(book, manifest);
      } catch (err) {
        message('Pembaca belum dapat dibuka', 'Naskah e-book gagal dimuat. Silakan muat ulang halaman.');
        console.error('E-book manifest load failed:', err);
      }
    } else if (hasChapters) {
      openChapterReader(book);
    } else if (hasPdf) {
      await openPdf(book);
    } else if (edition === 'web') {
      message('Naskah sedang disiapkan', 'Bab untuk edisi khusus web ini sedang disiapkan dan akan segera dimuat di halaman ini.');
    } else {
      message('Baca daring', 'Naskah lengkap buku ini dapat dibaca secara daring melalui tautan di bawah ini.');
    }
  } catch (error) {
    write($('book-title'), 'Ruang baca');
    message('Halaman belum dapat dimuat', 'Silakan muat ulang halaman atau kembali ke daftar karya.');
    console.error('Book page load failed:', error);
  }
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
else init();
