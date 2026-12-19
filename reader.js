const $ = (id) => document.getElementById(id);
const state = { pdf: null, page: 1, zoom: 'fit', text: false, expanded: false, render: null, queue: Promise.resolve(), chapter: 0, fontRem: 1.15 };
let storageKey;
let chapterStorageKey;

const readerPhrases = {
  "Memuat buku…": "Loading book…",
  "Menyiapkan naskah": "Preparing the manuscript",
  "Memuat buku untuk dibaca di halaman ini.": "Loading the book for reading on this page.",
  "Tersedia untuk dibaca langsung di web": "Available to read directly on this site",
  "Edisi khusus web — baca seluruh bab langsung melalui ruang baca di bawah ini.": "Web-exclusive edition — read chapters directly in the reading room below.",
  "Tersedia untuk dibaca": "Available to read",
  "Baca naskah langsung melalui pembaca di bawah ini.": "Read the manuscript using the reader below.",
  "Pembaca belum dapat dibuka": "The reader could not be opened",
  "Silakan coba lagi atau gunakan tautan Buka PDF.": "Please try again or use the Open PDF link.",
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
  "Layar penuh": "Full screen"
};

function english(text) {
  if (readerPhrases[text]) return readerPhrases[text];
  let match = /^Memuat halaman (\d+)…$/.exec(text);
  if (match) return `Loading page ${match[1]}…`;
  match = /^Halaman (\d+) dari (\d+)$/.exec(text);
  if (match) return `Page ${match[1]} of ${match[2]}`;
  match = /^Bab (\d+) dari (\d+)$/.exec(text);
  if (match) return `Chapter ${match[1]} of ${match[2]}`;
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

function message(title, text) {
  write($('availability-title'), title);
  write($('availability-message'), text);
}
function storedPage() {
  try { return Number(localStorage.getItem(storageKey)) || 1; } catch { return 1; }
}
function savePage() {
  try { localStorage.setItem(storageKey, String(state.page)); } catch { /* Optional storage */ }
}
function localFile(path) {
  const url = new URL(path, location.href);
  if (url.origin !== location.origin || !['http:', 'https:'].includes(url.protocol)) throw new Error('Berkas harus berasal dari situs ini.');
  return url.href;
}

// --- NATIVE HTML CHAPTER READER (FOR WEB-ONLY / DIRECT WEB EDITIONS) ---
function openChapterReader(book) {
  const chapters = book.chapters;
  const section = $('chapter-reader');
  const select = $('chapter-select');
  const kicker = $('chapter-kicker');
  const heading = $('chapter-heading');
  const prose = $('chapter-prose');
  const prev = $('chapter-prev');
  const next = $('chapter-next');
  const progress = $('chapter-progress');
  const paper = $('chapter-paper');

  chapterStorageKey = `khohar-chapter:${book.slug}`;
  try {
    const savedChapter = Number(localStorage.getItem(chapterStorageKey));
    if (Number.isFinite(savedChapter) && savedChapter >= 0 && savedChapter < chapters.length) {
      state.chapter = savedChapter;
    }
    const savedFont = Number(localStorage.getItem('khohar-reader-font'));
    if (savedFont >= 0.95 && savedFont <= 1.5) state.fontRem = savedFont;
  } catch { /* Optional */ }

  const applyFont = () => {
    paper.style.setProperty('--chapter-size', `${state.fontRem.toFixed(2)}rem`);
    try { localStorage.setItem('khohar-reader-font', String(state.fontRem)); } catch { /* Optional */ }
  };
  applyFont();

  select.innerHTML = '';
  chapters.forEach((ch, idx) => {
    const opt = document.createElement('option');
    opt.value = String(idx);
    opt.textContent = ch.title || `Bab ${idx + 1}`;
    select.appendChild(opt);
  });

  function renderChapter(index, scrollUp = false) {
    state.chapter = Math.max(0, Math.min(chapters.length - 1, index));
    const ch = chapters[state.chapter];
    select.value = String(state.chapter);
    write(kicker, `Bab ${state.chapter + 1} dari ${chapters.length}`);
    heading.textContent = ch.title || `Bab ${state.chapter + 1}`;

    prose.innerHTML = '';
    const paras = Array.isArray(ch.paragraphs) ? ch.paragraphs : String(ch.content || '').split(/\n\s*\n/);
    paras.forEach((pText) => {
      const clean = String(pText).trim();
      if (!clean) return;
      const p = document.createElement('p');
      p.textContent = clean;
      prose.appendChild(p);
    });

    prev.disabled = state.chapter <= 0;
    next.disabled = state.chapter >= chapters.length - 1;
    write(progress, `Bab ${state.chapter + 1} dari ${chapters.length}`);
    try { localStorage.setItem(chapterStorageKey, String(state.chapter)); } catch { /* Optional */ }
    if (scrollUp) section.scrollIntoView({ behavior: 'smooth' });
  }

  select.addEventListener('change', () => renderChapter(Number(select.value), false));
  prev.addEventListener('click', () => renderChapter(state.chapter - 1, true));
  next.addEventListener('click', () => renderChapter(state.chapter + 1, true));

  $('font-smaller').addEventListener('click', () => { state.fontRem = Math.max(0.95, state.fontRem - 0.08); applyFont(); });
  $('font-reset').addEventListener('click', () => { state.fontRem = 1.15; applyFont(); });
  $('font-larger').addEventListener('click', () => { state.fontRem = Math.min(1.45, state.fontRem + 0.08); applyFont(); });

  renderChapter(state.chapter, false);
  section.hidden = false;
  $('start-chapter-reading').hidden = false;
  $('fizzo-link').classList.remove('primary');
  message('Tersedia untuk dibaca langsung di web', 'Edisi khusus web — baca seluruh bab langsung melalui ruang baca di bawah ini.');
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

    const hasChapters = Array.isArray(book.chapters) && book.chapters.length > 0;
    const hasPdf = Boolean(book.pdfUrl);
    const edition = book.edition || ((hasChapters || hasPdf) && !book.fizzoUrl ? 'web' : 'fizzo');
    const editionPill = $('book-edition-pill');
    if (editionPill) {
      editionPill.hidden = false;
      editionPill.classList.toggle('is-web', edition === 'web');
      if (edition === 'web') write(editionPill, 'Eksklusif di Web (Tanpa Fizzo)');
      else if (edition === 'hybrid' || ((hasChapters || hasPdf) && book.fizzoUrl)) write(editionPill, 'Tersedia di Web & Fizzo');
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

    if (hasChapters) {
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
