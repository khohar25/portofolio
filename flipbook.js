const $ = (id) => document.getElementById(id);

const fbState = {
  pdf: null,
  book: null,
  toc: null,
  flip: null,
  totalPages: 0,
  currentIndex: 0, // 0-based PDF page index
  zoom: 1,
  pageRatio: 396 / 612, // exact 5.5 x 8.5 novel ratio
  isPortrait: false,
  renderedPages: new Set(),
  renderingPages: new Set(),
  storageKey: '',
};

const phrases = {
  "Konten buku dilindungi hak cipta · khoharrohman.my.id": "Book content is copyright protected · khoharrohman.my.id",
  "Tangkapan layar dan cetak dinonaktifkan untuk melindungi karya.": "Screenshots and printing are restricted to protect this work.",
  "Menyiapkan halaman buku…": "Preparing book pages…",
  "Gagal memuat buku. Silakan muat ulang halaman.": "Failed to load the book. Please reload the page.",
  "Keluar layar penuh": "Exit full screen",
  "Layar penuh": "Full screen",
};

function writeText(el, id, en = phrases[id] || id) {
  if (!el) return;
  if (window.SiteLanguage?.setText) window.SiteLanguage.setText(el, id, en);
  else el.textContent = id;
}

function localFile(path) {
  const url = new URL(path, location.href);
  if (url.origin !== location.origin || !['http:', 'https:'].includes(url.protocol)) {
    throw new Error('Berkas harus berasal dari situs ini.');
  }
  return url.href;
}

function showToast(idMsg) {
  const toast = $('fb-toast');
  if (!toast) return;
  writeText(toast, idMsg);
  toast.hidden = false;
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => { toast.hidden = true; }, 2500);
}

function drawCanvasWatermark(ctx, w, h, pageNum, bookTitle) {
  const isCover = pageNum === 1 || pageNum === fbState.totalPages;
  ctx.save();
  ctx.translate(w / 2, h / 2);
  ctx.rotate((-26 * Math.PI) / 180);
  const fontSize = Math.max(12, Math.round(w * 0.026));
  const subSize = Math.max(10, Math.round(w * 0.02));
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillStyle = isCover ? 'rgba(255, 255, 255, 0.14)' : 'rgba(28, 24, 20, 0.075)';

  const stepX = Math.max(300, Math.round(w * 0.95));
  const stepY = Math.max(170, Math.round(h * 0.28));
  for (let y = -h; y <= h; y += stepY) {
    for (let x = -w; x <= w; x += stepX) {
      ctx.font = `600 ${fontSize}px Georgia, serif`;
      ctx.fillText('© KHOHAR ROHMAN · KHOHARROHMAN.MY.ID', x, y - subSize * 0.7);
      ctx.font = `400 ${subSize}px Georgia, serif`;
      ctx.fillText(`${bookTitle} · Hak Cipta Dilindungi`, x, y + subSize * 0.7);
    }
  }
  ctx.restore();
}

async function renderPdfPageToSlot(pageNumber) {
  if (!fbState.pdf || pageNumber < 1 || pageNumber > fbState.totalPages) return;
  if (fbState.renderedPages.has(pageNumber) || fbState.renderingPages.has(pageNumber)) return;

  const slot = document.querySelector(`.flip-page[data-page="${pageNumber}"]`);
  if (!slot) return;

  fbState.renderingPages.add(pageNumber);
  try {
    const page = await fbState.pdf.getPage(pageNumber);
    const baseVp = page.getViewport({ scale: 1 });
    const targetW = Math.max(360, slot.clientWidth || 440);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const renderScale = (targetW / baseVp.width) * dpr * Math.max(1, Math.min(1.6, fbState.zoom));
    const viewport = page.getViewport({ scale: renderScale });

    const canvas = document.createElement('canvas');
    canvas.width = Math.floor(viewport.width);
    canvas.height = Math.floor(viewport.height);
    const ctx = canvas.getContext('2d', { alpha: false });
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    await page.render({ canvasContext: ctx, viewport }).promise;
    drawCanvasWatermark(ctx, canvas.width, canvas.height, pageNumber, fbState.book.title);

    slot.innerHTML = '';
    slot.appendChild(canvas);
    fbState.renderedPages.add(pageNumber);
  } catch (err) {
    console.error(`Failed to render PDF page ${pageNumber}:`, err);
  } finally {
    fbState.renderingPages.delete(pageNumber);
  }
}

function pruneDistantPages(centerPage) {
  for (const p of Array.from(fbState.renderedPages)) {
    if (Math.abs(p - centerPage) > 14) {
      const slot = document.querySelector(`.flip-page[data-page="${p}"]`);
      if (slot) {
        slot.innerHTML = `<span class="flip-page-placeholder">${p}</span>`;
      }
      fbState.renderedPages.delete(p);
    }
  }
}

async function ensureWindowRendered(centerIndex) {
  const centerPage = centerIndex + 1;
  const order = [0, 1, -1, 2, -2, 3, -3, 4, 5];
  for (const offset of order) {
    const p = centerPage + offset;
    if (p >= 1 && p <= fbState.totalPages) {
      await renderPdfPageToSlot(p);
    }
  }
  pruneDistantPages(centerPage);
}

function computePageDimensions() {
  const wrap = $('fb-stage-wrap');
  const isPortrait = window.innerWidth < 860;
  fbState.isPortrait = isPortrait;
  const padX = isPortrait ? 18 : 112;
  const padY = isPortrait ? 20 : 32;
  const availW = Math.max(240, wrap.clientWidth - padX);
  const availH = Math.max(320, wrap.clientHeight - padY);
  const maxPageW = isPortrait ? availW : Math.floor(availW / 2);

  let pageH = availH;
  let pageW = Math.floor(pageH * fbState.pageRatio);
  if (pageW > maxPageW) {
    pageW = maxPageW;
    pageH = Math.floor(pageW / fbState.pageRatio);
  }
  return { pageW: Math.max(210, pageW), pageH: Math.max(320, pageH), isPortrait };
}

function syncHud(pageIndex) {
  fbState.currentIndex = pageIndex;
  const pdfPage = pageIndex + 1;
  const input = $('fb-page-input');
  if (input) input.value = String(pdfPage);
  const totalEl = $('fb-page-total');
  if (totalEl) totalEl.textContent = `/ ${fbState.totalPages}`;

  const noteEl = $('fb-book-page-note');
  if (noteEl && fbState.toc) {
    const offset = Number(fbState.toc.pageOffset || 0);
    const totalBook = Number(fbState.toc.totalBookPages || 0);
    if (pdfPage === 1) {
      writeText(noteEl, '· Sampul Depan', '· Front Cover');
    } else if (pdfPage === fbState.totalPages) {
      writeText(noteEl, '· Sampul Belakang', '· Back Cover');
    } else if (offset > 0 && pdfPage > offset && pdfPage <= offset + totalBook) {
      const bp = pdfPage - offset;
      writeText(noteEl, `· Hal. Buku ${bp}/${totalBook}`, `· Book p. ${bp}/${totalBook}`);
    } else {
      noteEl.textContent = '';
    }
  }

  const atStart = pageIndex <= 0;
  const atEnd = pageIndex >= fbState.totalPages - 1;
  $('fb-prev').disabled = atStart;
  $('fb-next').disabled = atEnd;
  $('fb-side-prev').disabled = atStart;
  $('fb-side-next').disabled = atEnd;

  // Highlight active TOC item
  const tocItems = Array.from(document.querySelectorAll('#fb-toc-list .fb-toc-item'));
  let activeBtn = null;
  for (const btn of tocItems) {
    const p = Number(btn.dataset.pdfPage);
    if (p <= pdfPage) activeBtn = btn;
    btn.classList.remove('is-active');
  }
  if (activeBtn) activeBtn.classList.add('is-active');

  try { localStorage.setItem(fbState.storageKey, String(pdfPage)); } catch { /* Optional */ }
}

function mountFlipbook(startIndex = 0) {
  const zoomCanvas = $('fb-zoom-canvas');
  if (fbState.flip) {
    try { fbState.flip.destroy(); } catch { /* ignore */ }
    fbState.flip = null;
  }
  fbState.renderedPages.clear();
  fbState.renderingPages.clear();
  zoomCanvas.innerHTML = '';
  const mount = document.createElement('div');
  mount.className = 'fb-book-mount';
  mount.id = 'fb-book-mount';
  mount.setAttribute('aria-label', 'Pembaca buku flipbook');
  zoomCanvas.appendChild(mount);

  const { pageW, pageH, isPortrait } = computePageDimensions();

  const frag = document.createDocumentFragment();
  for (let p = 1; p <= fbState.totalPages; p++) {
    const div = document.createElement('div');
    div.className = 'flip-page';
    div.dataset.page = String(p);
    if (p === 1 || p === fbState.totalPages) {
      div.dataset.density = 'hard';
      div.classList.add('--hard');
    }
    div.innerHTML = `<span class="flip-page-placeholder">${p}</span>`;
    frag.appendChild(div);
  }
  mount.appendChild(frag);

  const PageFlipCtor = window.St?.PageFlip;
  if (!PageFlipCtor) throw new Error('StPageFlip library not loaded');

  const flip = new PageFlipCtor(mount, {
    width: pageW,
    height: pageH,
    size: 'fixed',
    minWidth: 200,
    maxWidth: 1100,
    minHeight: 300,
    maxHeight: 1500,
    showCover: true,
    usePortrait: isPortrait,
    maxShadowOpacity: 0.45,
    mobileScrollSupport: false,
    swipeDistance: 30,
    flippingTime: 650,
    startPage: Math.max(0, Math.min(fbState.totalPages - 1, startIndex)),
    drawShadow: true,
    useMouseEvents: true,
  });

  flip.loadFromHTML(mount.querySelectorAll('.flip-page'));
  flip.on('flip', (e) => {
    const idx = Number(e.data) || 0;
    syncHud(idx);
    ensureWindowRendered(idx);
  });

  fbState.flip = flip;
  syncHud(startIndex);
  return ensureWindowRendered(startIndex);
}

function buildTocDrawer() {
  const listEl = $('fb-toc-list');
  const metaEl = $('fb-toc-meta');
  if (!listEl || !fbState.toc?.items?.length) {
    if ($('fb-toc-btn')) $('fb-toc-btn').hidden = true;
    return;
  }
  if (metaEl) {
    writeText(
      metaEl,
      `${fbState.totalPages} halaman penuh · ${fbState.toc.totalBookPages || fbState.totalPages} hal. isi`,
      `${fbState.totalPages} full pages · ${fbState.toc.totalBookPages || fbState.totalPages} text pages`
    );
  }

  const groups = new Map();
  for (const item of fbState.toc.items) {
    if (!groups.has(item.group)) groups.set(item.group, []);
    groups.get(item.group).push(item);
  }

  listEl.innerHTML = '';
  for (const [gName, items] of groups.entries()) {
    const wrap = document.createElement('div');
    wrap.className = 'fb-toc-group';
    const h3 = document.createElement('h3');
    h3.textContent = gName;
    wrap.appendChild(h3);

    for (const item of items) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'fb-toc-item';
      btn.dataset.pdfPage = String(item.pdfPage);
      const t = document.createElement('span');
      t.textContent = item.title;
      const p = document.createElement('span');
      p.className = 'fb-toc-page';
      p.textContent = item.bookPage ? `Hal. ${item.bookPage}` : `PDF ${item.pdfPage}`;
      btn.append(t, p);
      btn.addEventListener('click', () => {
        const idx = Math.max(0, Math.min(fbState.totalPages - 1, item.pdfPage - 1));
        fbState.flip?.turnToPage(idx);
        syncHud(idx);
        ensureWindowRendered(idx);
        $('fb-toc-drawer').hidden = true;
        $('fb-toc-btn').setAttribute('aria-expanded', 'false');
      });
      wrap.appendChild(btn);
    }
    listEl.appendChild(wrap);
  }
}

function applyZoom() {
  const canvasWrap = $('fb-zoom-canvas');
  if (canvasWrap) canvasWrap.style.transform = `scale(${fbState.zoom.toFixed(2)})`;
  const lbl = $('fb-zoom-reset');
  if (lbl) lbl.textContent = `${Math.round(fbState.zoom * 100)}%`;
}

function enableProtection() {
  const stage = $('fb-stage-wrap');
  const shield = $('fb-shield');
  const resumeBtn = $('fb-shield-resume');

  const activateShield = (showModal = true) => {
    stage?.classList.add('is-shielded');
    if (showModal && shield) shield.hidden = false;
  };
  const deactivateShield = () => {
    stage?.classList.remove('is-shielded');
    if (shield) shield.hidden = true;
  };

  resumeBtn?.addEventListener('click', deactivateShield);

  const block = (e) => {
    if (['INPUT'].includes(e.target.tagName)) return;
    e.preventDefault();
    showToast('Konten buku dilindungi hak cipta · khoharrohman.my.id');
  };
  document.addEventListener('copy', block);
  document.addEventListener('cut', block);
  document.addEventListener('contextmenu', block);
  document.addEventListener('dragstart', (e) => e.preventDefault());

  document.addEventListener('keydown', (e) => {
    const key = String(e.key || '').toLowerCase();
    const ctrl = e.ctrlKey || e.metaKey;

    if (e.key === 'PrintScreen' || (e.metaKey && e.shiftKey && ['s', '3', '4', '5'].includes(key))) {
      e.preventDefault();
      activateShield(true);
      showToast('Tangkapan layar dan cetak dinonaktifkan untuk melindungi karya.');
      try { navigator.clipboard?.writeText?.('Hak Cipta Dilindungi · Khohar Muhamad Fatahurrohman (khoharrohman.my.id)'); } catch { /* Optional */ }
      return;
    }
    if (ctrl && ['c', 'x', 'a', 's', 'p', 'u'].includes(key)) {
      if (e.target.tagName === 'INPUT' && ['a', 'c'].includes(key)) return;
      e.preventDefault();
      if (key === 'p') activateShield(true);
      showToast('Konten buku dilindungi hak cipta · khoharrohman.my.id');
      return;
    }
    if (e.key === 'F12' || (ctrl && e.shiftKey && ['i', 'j', 'c'].includes(key))) {
      e.preventDefault();
      showToast('Konten buku dilindungi hak cipta · khoharrohman.my.id');
    }
  }, true);

  document.addEventListener('keyup', (e) => {
    if (e.key === 'PrintScreen') {
      activateShield(true);
      showToast('Tangkapan layar dan cetak dinonaktifkan untuk melindungi karya.');
      try { navigator.clipboard?.writeText?.('Hak Cipta Dilindungi · Khohar Muhamad Fatahurrohman (khoharrohman.my.id)'); } catch { /* Optional */ }
    }
  }, true);

  window.addEventListener('blur', () => activateShield(false));
  window.addEventListener('focus', () => {
    if (shield && shield.hidden) deactivateShield();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) activateShield(false);
    else if (shield && shield.hidden) deactivateShield();
  });
}

function wireControls() {
  $('fb-prev')?.addEventListener('click', () => fbState.flip?.flipPrev());
  $('fb-next')?.addEventListener('click', () => fbState.flip?.flipNext());
  $('fb-side-prev')?.addEventListener('click', () => fbState.flip?.flipPrev());
  $('fb-side-next')?.addEventListener('click', () => fbState.flip?.flipNext());

  $('fb-page-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const val = Number($('fb-page-input').value);
    if (!Number.isFinite(val)) return;
    const idx = Math.max(0, Math.min(fbState.totalPages - 1, Math.trunc(val) - 1));
    fbState.flip?.turnToPage(idx);
    syncHud(idx);
    ensureWindowRendered(idx);
  });

  $('fb-toc-btn')?.addEventListener('click', () => {
    const drawer = $('fb-toc-drawer');
    const open = drawer.hidden;
    drawer.hidden = !open;
    $('fb-toc-btn').setAttribute('aria-expanded', String(open));
  });
  $('fb-toc-close')?.addEventListener('click', () => {
    $('fb-toc-drawer').hidden = true;
    $('fb-toc-btn').setAttribute('aria-expanded', 'false');
  });

  $('fb-zoom-out')?.addEventListener('click', () => {
    fbState.zoom = Math.max(0.8, Number((fbState.zoom - 0.15).toFixed(2)));
    applyZoom();
  });
  $('fb-zoom-reset')?.addEventListener('click', () => {
    fbState.zoom = 1;
    applyZoom();
  });
  $('fb-zoom-in')?.addEventListener('click', () => {
    fbState.zoom = Math.min(2.0, Number((fbState.zoom + 0.15).toFixed(2)));
    applyZoom();
  });

  $('fb-fullscreen')?.addEventListener('click', async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch { /* ignore */ }
  });
  document.addEventListener('fullscreenchange', () => {
    writeText($('fb-fullscreen'), document.fullscreenElement ? 'Keluar layar penuh' : 'Layar penuh');
    setTimeout(() => mountFlipbook(fbState.currentIndex), 150);
  });

  document.addEventListener('keydown', (e) => {
    if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName) || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === 'Escape' && !$('fb-toc-drawer').hidden) {
      $('fb-toc-drawer').hidden = true;
      $('fb-toc-btn').setAttribute('aria-expanded', 'false');
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      fbState.flip?.flipPrev();
    } else if (e.key === 'ArrowRight') {
      e.preventDefault();
      fbState.flip?.flipNext();
    }
  });

  let resizeTimer;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      if (fbState.pdf) mountFlipbook(fbState.currentIndex);
    }, 220);
  });
}

async function init() {
  enableProtection();
  wireControls();

  try {
    const params = new URLSearchParams(location.search);
    const slug = params.get('buku') || 'batal-sejak-semula';
    const res = await fetch('./buku.json', { cache: 'no-cache' });
    if (!res.ok) throw new Error('Book catalog unavailable');
    const books = await res.json();
    const book = books.find((b) => b.slug === slug);
    if (!book || !book.flipbookPdf) throw new Error('Flipbook PDF not found for this title');

    fbState.book = book;
    fbState.storageKey = `khohar-flipbook:${book.slug}`;
    document.title = `${book.title} | Flipbook E-Book`;
    $('fb-title').textContent = book.title;
    $('fb-back-link').href = `baca.html?buku=${encodeURIComponent(book.slug)}`;

    if (book.tocUrl) {
      try {
        const tocRes = await fetch(localFile(book.tocUrl), { cache: 'no-cache' });
        if (tocRes.ok) fbState.toc = await tocRes.json();
      } catch { /* Optional TOC */ }
    }

    const pdfjs = await import('./vendor/pdfjs/build/pdf.mjs');
    pdfjs.GlobalWorkerOptions.workerSrc = new URL('./vendor/pdfjs/build/pdf.worker.mjs', import.meta.url).href;
    fbState.pdf = await pdfjs.getDocument({
      url: localFile(book.flipbookPdf),
      cMapUrl: new URL('./vendor/pdfjs/cmaps/', import.meta.url).href,
      cMapPacked: true,
      standardFontDataUrl: new URL('./vendor/pdfjs/standard_fonts/', import.meta.url).href,
      wasmUrl: new URL('./vendor/pdfjs/wasm/', import.meta.url).href,
      isEvalSupported: false,
    }).promise;

    fbState.totalPages = fbState.pdf.numPages;
    const firstPage = await fbState.pdf.getPage(1);
    const vp1 = firstPage.getViewport({ scale: 1 });
    fbState.pageRatio = vp1.width / vp1.height;
    $('fb-page-input').max = String(fbState.totalPages);

    buildTocDrawer();

    // Restore saved page or deep-link ?hal=N
    let startPage = 1;
    const reqHal = Number(params.get('hal'));
    if (Number.isFinite(reqHal) && reqHal >= 1 && reqHal <= fbState.totalPages) {
      startPage = Math.trunc(reqHal);
    } else {
      try {
        const saved = Number(localStorage.getItem(fbState.storageKey));
        if (Number.isFinite(saved) && saved >= 1 && saved <= fbState.totalPages) startPage = Math.trunc(saved);
      } catch { /* Optional */ }
    }

    await mountFlipbook(startPage - 1);
    $('fb-loader').hidden = true;
  } catch (err) {
    console.error('Flipbook init failed:', err);
    writeText($('fb-loader-text'), 'Gagal memuat buku. Silakan muat ulang halaman.');
    const spinner = document.querySelector('.fb-spinner');
    if (spinner) spinner.hidden = true;
  }
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
else init();
