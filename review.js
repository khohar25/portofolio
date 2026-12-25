(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);

  const state = {
    username: '',
    drafts: [],
    selectedId: null,
    previewLang: 'id',
    serverOffsetMs: 0,
    pollTimer: null,
    tickTimer: null,
  };

  function statusMeta(status) {
    if (status === 'revising') return { label: 'Sedang Direvisi AI', cls: 'status-revising' };
    if (status === 'publishing') return { label: 'Sedang Diterbitkan', cls: 'status-publishing' };
    return { label: 'Menunggu Tinjauan', cls: 'status-pending' };
  }

  function showToast(msg, variant = 'info') {
    const el = $('global-toast');
    if (!el) return;
    el.textContent = msg;
    el.className = 'toast' + (variant === 'error' ? ' is-error' : variant === 'ok' ? ' is-ok' : '');
    el.hidden = false;
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => { el.hidden = true; }, 5000);
  }

  function draftSlot(draft) {
    return draft.scheduledAt || draft.autoPublishAt || '';
  }

  function formatCountdown(isoTarget) {
    if (!isoTarget) return '';
    const targetMs = Date.parse(isoTarget);
    if (Number.isNaN(targetMs)) return '';
    const nowMs = Date.now() + state.serverOffsetMs;
    const diffMs = targetMs - nowMs;
    if (diffMs <= 0) return 'Siap tayang (jadwal berikutnya)';
    const totalMin = Math.floor(diffMs / 60000);
    const days = Math.floor(totalMin / 1440);
    const hours = Math.floor((totalMin % 1440) / 60);
    const mins = totalMin % 60;
    if (days > 0) return `Tayang dalam ${days}h ${hours}j`;
    if (hours > 0) return `Tayang dalam ${hours}j ${mins}m`;
    return `Tayang dalam ${Math.max(1, mins)}m`;
  }

  function toWibInputValue(isoTs) {
    if (!isoTs) return '';
    const ms = Date.parse(isoTs);
    if (Number.isNaN(ms)) return '';
    const wibMs = ms + 7 * 60 * 60 * 1000;
    return new Date(wibMs).toISOString().slice(0, 16);
  }

  function formatWibShort(isoTs) {
    if (!isoTs) return '-';
    const d = new Date(isoTs);
    if (Number.isNaN(d.getTime())) return isoTs;
    try {
      return new Intl.DateTimeFormat('id-ID', {
        timeZone: 'Asia/Jakarta',
        day: '2-digit',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
      }).format(d) + ' WIB';
    } catch {
      return isoTs;
    }
  }

  async function apiFetch(path, options = {}) {
    const headers = {
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers || {}),
    };
    const res = await fetch(path, {
      ...options,
      credentials: 'same-origin',
      headers,
      cache: 'no-store',
    });
    const data = await res.json().catch(() => ({}));
    return { ok: res.ok, status: res.status, data };
  }

  function syncPolling() {
    const needsPoll = state.drafts.some((d) => d.status === 'revising' || d.status === 'publishing');
    $('poll-indicator').hidden = !needsPoll;
    if (needsPoll && !state.pollTimer) {
      state.pollTimer = setInterval(() => loadDrafts(false), 20000);
    } else if (!needsPoll && state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function renderDraftList() {
    const listEl = $('draft-list');
    listEl.innerHTML = '';
    $('queue-count').textContent = `${state.drafts.length} draf`;

    if (!state.drafts.length) {
      const p = document.createElement('p');
      p.className = 'muted-sm';
      p.style.padding = '0.75rem';
      p.textContent = 'Antrean kosong.';
      listEl.appendChild(p);
      return;
    }

    for (const draft of state.drafts) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'draft-item' + (draft.id === state.selectedId ? ' is-selected' : '');

      const st = statusMeta(draft.status);
      const badge = document.createElement('span');
      badge.className = `status-badge ${st.cls}`;
      badge.textContent = st.label;

      const title = document.createElement('p');
      title.className = 'draft-item-title';
      title.textContent = draft.article?.title || draft.id;

      const meta = document.createElement('div');
      meta.className = 'draft-item-meta';
      const cat = document.createElement('span');
      cat.textContent = draft.article?.category || draft.article?.kind || '-';
      const rev = document.createElement('span');
      rev.textContent = `Revisi: ${draft.revisionCount || 0}x`;
      meta.append(cat, rev);

      btn.append(badge, title, meta);

      const slotIso = draftSlot(draft);
      if (draft.status === 'pending_review' && slotIso) {
        const timer = document.createElement('span');
        timer.className = 'draft-item-timer';
        timer.dataset.target = slotIso;
        timer.textContent = `Jadwal: ${formatWibShort(slotIso)} (${formatCountdown(slotIso)})`;
        btn.appendChild(timer);
      }

      btn.addEventListener('click', () => {
        state.selectedId = draft.id;
        renderDraftList();
        renderDetail();
      });
      listEl.appendChild(btn);
    }
  }

  function appendAuditCell(dl, label, value) {
    const wrap = document.createElement('div');
    wrap.className = 'audit-cell';
    const dt = document.createElement('dt');
    dt.textContent = label;
    const dd = document.createElement('dd');
    dd.textContent = value;
    wrap.append(dt, dd);
    dl.appendChild(wrap);
  }

  function renderDetail() {
    const draft = state.drafts.find((d) => d.id === state.selectedId);
    if (!draft) {
      $('empty-preview').hidden = false;
      $('draft-detail').hidden = true;
      return;
    }
    $('empty-preview').hidden = true;
    $('draft-detail').hidden = false;

    const art = draft.article || {};
    const rep = draft.report || {};
    const isEn = state.previewLang === 'en';
    const isBusy = draft.status === 'revising' || draft.status === 'publishing';

    const st = statusMeta(draft.status);
    const badge = $('detail-status-badge');
    badge.className = `status-badge ${st.cls}`;
    badge.textContent = st.label;

    const slotIso = draftSlot(draft);
    const auditStrip = $('audit-strip');
    auditStrip.innerHTML = '';
    appendAuditCell(auditStrip, 'Model Penulis', rep.modelUsed || '-');
    appendAuditCell(auditStrip, 'Audit Fakta', rep.auditModelUsed ? `${rep.auditModelUsed} (${rep.confidence || '-'})` : (rep.confidence || '-'));
    appendAuditCell(auditStrip, 'Jumlah Revisi', `${draft.revisionCount || 0} kali`);
    appendAuditCell(
      auditStrip,
      'Jadwal Terbit',
      draft.status === 'pending_review' ? formatWibShort(slotIso) : st.label,
    );

    const scheduleInput = $('schedule-input');
    if (scheduleInput) scheduleInput.value = toWibInputValue(slotIso);

    const banner = $('preview-banner');
    if (art.kind === 'fiksi') {
      banner.textContent = isEn
        ? 'Fiction: Imaginative short story inspired by local culture and traditions.'
        : 'Fiksi (Cerita Rekaan): Cerita imajinatif berlatar tradisi dan budaya lokal.';
    } else {
      banner.textContent = isEn
        ? 'Nonfiction: Grounded in verified legal, historical, or factual sources listed below.'
        : 'Nonfiksi (Kajian & Fakta): Berbasis sumber hukum, sejarah, atau fakta terverifikasi di bawah.';
    }

    $('preview-category').textContent = (isEn ? (art.categoryEn || art.category) : art.category) || art.kind || '';
    $('preview-title').textContent = (isEn ? (art.titleEn || art.title) : art.title) || draft.id;
    $('preview-excerpt').textContent = (isEn ? (art.excerptEn || art.excerpt) : art.excerpt) || '';

    const bodyEl = $('preview-body');
    bodyEl.innerHTML = '';
    const blocks = Array.isArray(art.paragraphs) ? art.paragraphs : [];
    const blocksEn = Array.isArray(art.paragraphsEn) ? art.paragraphsEn : [];

    blocks.forEach((blk, idx) => {
      if (typeof blk === 'string') {
        const p = document.createElement('p');
        const enStr = typeof blocksEn[idx] === 'string' ? blocksEn[idx] : blocksEn[idx]?.text;
        p.textContent = isEn && enStr ? enStr : blk;
        bodyEl.appendChild(p);
      } else if (blk && typeof blk === 'object') {
        if (blk.type === 'heading') {
          const h2 = document.createElement('h2');
          h2.textContent = isEn && blk.textEn ? blk.textEn : (blk.text || '');
          bodyEl.appendChild(h2);
        } else {
          const p = document.createElement('p');
          p.textContent = isEn && blk.textEn ? blk.textEn : (blk.text || '');
          bodyEl.appendChild(p);
        }
      }
    });

    // Sources
    const sources = Array.isArray(art.sources) ? art.sources : [];
    const srcWrap = $('preview-sources-wrap');
    const srcList = $('preview-sources-list');
    srcList.innerHTML = '';
    if (sources.length) {
      for (const s of sources) {
        const li = document.createElement('li');
        if (s.url) {
          const a = document.createElement('a');
          a.href = s.url;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.textContent = (isEn && s.labelEn ? s.labelEn : s.label) || s.url;
          li.appendChild(a);
        } else {
          li.textContent = (isEn && s.labelEn ? s.labelEn : s.label) || '';
        }
        srcList.appendChild(li);
      }
      srcWrap.hidden = false;
    } else {
      srcWrap.hidden = true;
    }

    // Fact-check corrections & warnings
    const notes = [];
    for (const c of (rep.corrections || [])) notes.push(`Koreksi: ${c}`);
    for (const w of (rep.warnings || [])) notes.push(`Catatan cek manual: ${w}`);
    const notesWrap = $('audit-notes-wrap');
    const notesList = $('audit-notes-list');
    notesList.innerHTML = '';
    if (notes.length) {
      for (const text of notes) {
        const li = document.createElement('li');
        li.textContent = text;
        notesList.appendChild(li);
      }
      notesWrap.hidden = false;
    } else {
      notesWrap.hidden = true;
    }

    // Revision history
    const history = Array.isArray(draft.revisionHistory) ? draft.revisionHistory : [];
    const histWrap = $('revision-history-wrap');
    const histList = $('revision-history-list');
    histList.innerHTML = '';
    if (history.length || draft.lastRevisionNotes) {
      for (const item of history) {
        const li = document.createElement('li');
        li.textContent = `${formatWibShort(item.at)}: ${item.notes}`;
        histList.appendChild(li);
      }
      if (draft.lastRevisionNotes && draft.status === 'revising') {
        const li = document.createElement('li');
        li.textContent = `Sedang diproses AI: ${draft.lastRevisionNotes}`;
        histList.appendChild(li);
      }
      histWrap.hidden = false;
    } else {
      histWrap.hidden = true;
    }

    $('btn-approve').disabled = isBusy;
    $('btn-reject').disabled = isBusy;
    $('btn-revise').disabled = isBusy;
    $('revise-notes').disabled = isBusy;
    if ($('schedule-input')) $('schedule-input').disabled = isBusy;
    if ($('btn-reschedule')) $('btn-reschedule').disabled = isBusy;
  }

  async function loadDrafts(showFeedback = false) {
    const res = await apiFetch('/api/drafts');
    if (res.status === 401) {
      resetToLogin('Sesi berakhir. Silakan login kembali.');
      return false;
    }
    if (!res.ok) {
      if (showFeedback) showToast(res.data?.error || 'Gagal memuat antrean draf.', 'error');
      return false;
    }

    if (res.data?.serverTime) {
      const serverMs = Date.parse(res.data.serverTime);
      if (!Number.isNaN(serverMs)) state.serverOffsetMs = serverMs - Date.now();
    }

    state.drafts = Array.isArray(res.data?.drafts) ? res.data.drafts : [];
    if (!state.drafts.some((d) => d.id === state.selectedId)) {
      state.selectedId = state.drafts[0]?.id || null;
    }

    renderDraftList();
    renderDetail();
    syncPolling();
    if (showFeedback) showToast(`Antrean diperbarui (${state.drafts.length} draf).`, 'ok');
    return true;
  }

  function enterWorkspace() {
    $('auth-gate').hidden = true;
    $('workspace').hidden = false;
    const ub = $('user-badge');
    if (ub && state.username) {
      ub.textContent = state.username;
      ub.hidden = false;
    }
    if (!state.tickTimer) {
      state.tickTimer = setInterval(() => {
        document.querySelectorAll('.draft-item-timer[data-target]').forEach((el) => {
          const t = el.dataset.target;
          el.textContent = `Jadwal: ${formatWibShort(t)} (${formatCountdown(t)})`;
        });
      }, 30000);
    }
  }

  function resetToLogin(errMsg = '') {
    state.username = '';
    state.drafts = [];
    state.selectedId = null;
    if (state.pollTimer) { clearInterval(state.pollTimer); state.pollTimer = null; }
    if (state.tickTimer) { clearInterval(state.tickTimer); state.tickTimer = null; }
    const ub = $('user-badge');
    if (ub) { ub.textContent = ''; ub.hidden = true; }
    $('workspace').hidden = true;
    $('auth-gate').hidden = false;
    $('password-input').value = '';
    if (errMsg) {
      $('auth-error').textContent = errMsg;
      $('auth-error').hidden = false;
    } else {
      $('auth-error').hidden = true;
    }
  }

  async function logout(errMsg = '') {
    try { await apiFetch('/api/auth', { method: 'DELETE' }); } catch { /* ignore */ }
    resetToLogin(errMsg);
  }

  // Events
  $('toggle-pw-vis').addEventListener('click', () => {
    const inp = $('password-input');
    const isPw = inp.type === 'password';
    inp.type = isPw ? 'text' : 'password';
    $('toggle-pw-vis').textContent = isPw ? 'Tutup' : 'Lihat';
  });

  $('auth-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const username = $('username-input').value.trim();
    const password = $('password-input').value;
    if (!username || !password) return;
    $('auth-submit').disabled = true;
    $('auth-error').hidden = true;

    const res = await apiFetch('/api/auth', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    $('auth-submit').disabled = false;

    if (res.ok && res.data?.authenticated) {
      $('password-input').value = '';
      state.username = res.data.username || username;
      const loaded = await loadDrafts(false);
      if (loaded) enterWorkspace();
    } else {
      $('auth-error').textContent = res.data?.error || 'Username atau kata sandi salah.';
      $('auth-error').hidden = false;
    }
  });

  $('btn-logout').addEventListener('click', () => logout());
  $('btn-refresh').addEventListener('click', () => loadDrafts(true));

  $('btn-theme').addEventListener('click', () => {
    const root = document.documentElement;
    const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-theme', next);
    try { localStorage.setItem('siteTheme', next); } catch { /* ignore */ }
  });

  $('btn-toggle-create').addEventListener('click', () => {
    $('create-panel').hidden = !$('create-panel').hidden;
  });
  $('btn-close-create').addEventListener('click', () => {
    $('create-panel').hidden = true;
  });

  $('create-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    $('btn-submit-create').disabled = true;
    const rawCount = String($('create-count')?.value || '1').trim();
    const isLimit = rawCount === 'limit';
    const count = isLimit ? 'limit' : (Number(rawCount) || 1);
    const payload = {
      action: 'create',
      count,
      kind: $('create-kind').value,
      model: $('create-model').value,
      category: $('create-category').value.trim(),
      topic: count === 1 ? $('create-topic').value.trim() : '',
    };
    const res = await apiFetch('/api/drafts', { method: 'POST', body: JSON.stringify(payload) });
    $('btn-submit-create').disabled = false;
    if (res.ok) {
      $('create-panel').hidden = true;
      $('create-topic').value = '';
      if (isLimit || Number(count) > 1) {
        $('poll-indicator').hidden = false;
        if (!state.pollTimer) {
          state.pollTimer = setInterval(() => loadDrafts(false), 20000);
        }
      }
      showToast(
        isLimit
          ? 'Produksi terus-menerus dimulai (berhenti otomatis saat limit API tercapai). Draf akan muncul satu per satu di antrean ini.'
          : count > 1
            ? `Permintaan ${count} stok draf dikirim ke AI. Setiap draf akan muncul bertahap dan otomatis terjadwal pada slot 07.00, 12.00, dan 17.00 WIB.`
            : 'Permintaan draf baru dikirim ke AI. Biasanya siap dalam 45 sampai 90 detik, klik Muat Ulang untuk mengecek.',
        'ok',
      );
    } else {
      showToast(res.data?.error || 'Gagal memicu generator.', 'error');
    }
  });

  $('schedule-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = state.selectedId;
    const val = $('schedule-input').value;
    if (!id || !val) return;
    $('btn-reschedule').disabled = true;
    const res = await apiFetch('/api/drafts', {
      method: 'POST',
      body: JSON.stringify({
        action: 'reschedule',
        id,
        scheduledAt: `${val}:00+07:00`,
      }),
    });
    $('btn-reschedule').disabled = false;
    if (res.ok) {
      showToast(`Jadwal terbit diperbarui ke ${formatWibShort(res.data.scheduledAt)}.`, 'ok');
      await loadDrafts(false);
    } else {
      showToast(res.data?.error || 'Gagal memperbarui jadwal terbit.', 'error');
    }
  });

  document.querySelectorAll('[data-preview-lang]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.previewLang = btn.dataset.previewLang;
      document.querySelectorAll('[data-preview-lang]').forEach((b) => {
        const active = b === btn;
        b.classList.toggle('is-active', active);
        b.setAttribute('aria-selected', String(active));
      });
      renderDetail();
    });
  });

  $('btn-approve').addEventListener('click', async () => {
    const id = state.selectedId;
    if (!id) return;
    $('btn-approve').disabled = true;
    const res = await apiFetch('/api/drafts', {
      method: 'POST',
      body: JSON.stringify({ action: 'approve', id }),
    });
    if (res.ok) {
      showToast('Draf disetujui dan sedang diterbitkan otomatis ke khoharrohman.my.id.', 'ok');
      await loadDrafts(false);
    } else {
      showToast(res.data?.error || 'Gagal menyetujui draf.', 'error');
      $('btn-approve').disabled = false;
    }
  });

  $('btn-reject').addEventListener('click', async () => {
    const id = state.selectedId;
    if (!id) return;
    if (!window.confirm('Yakin tolak dan hapus draf ini? Draf tidak akan di-upload ke situs utama.')) return;
    $('btn-reject').disabled = true;
    const res = await apiFetch('/api/drafts', {
      method: 'POST',
      body: JSON.stringify({ action: 'reject', id }),
    });
    if (res.ok) {
      showToast('Draf ditolak dan dihapus dari antrean.', 'ok');
      await loadDrafts(false);
    } else {
      showToast(res.data?.error || 'Gagal menghapus draf.', 'error');
      $('btn-reject').disabled = false;
    }
  });

  $('revise-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = state.selectedId;
    const notes = $('revise-notes').value.trim();
    if (!id || !notes) return;
    $('btn-revise').disabled = true;
    const res = await apiFetch('/api/drafts', {
      method: 'POST',
      body: JSON.stringify({
        action: 'revise',
        id,
        notes,
        model: $('revise-model').value,
      }),
    });
    if (res.ok) {
      $('revise-notes').value = '';
      const movedTo = res.data?.scheduledAt ? formatWibShort(res.data.scheduledAt) : '';
      const promotedSlot = res.data?.promotedScheduledAt ? formatWibShort(res.data.promotedScheduledAt) : '';
      const msg = res.data?.promotedId && movedTo && promotedSlot
        ? `Revisi dikirim ke AI. Draf ini mundur ke ${movedTo} dan draf berikutnya naik menggantikan slot ${promotedSlot}.`
        : movedTo
          ? `Revisi dikirim ke AI. Draf ini mundur ke ${movedTo} dan ditahan sampai selesai direvisi.`
          : 'Catatan revisi dikirim ke AI. Draf ditahan dari auto-upload dan akan diperbarui otomatis di sini.';
      showToast(msg, 'ok');
      await loadDrafts(false);
    } else {
      showToast(res.data?.error || 'Gagal mengirim revisi.', 'error');
      $('btn-revise').disabled = false;
    }
  });

  // Check existing HttpOnly session cookie on load
  apiFetch('/api/auth').then(async (res) => {
    if (res.ok && res.data?.authenticated) {
      state.username = res.data.username || '';
      const loaded = await loadDrafts(false);
      if (loaded) enterWorkspace();
    } else if (res.ok && res.data?.loginConfigured === false) {
      $('auth-error').textContent = 'Login belum dikonfigurasi di Vercel. Tambahkan variabel REVIEW_USERNAME dan REVIEW_PASSWORD lalu redeploy.';
      $('auth-error').hidden = false;
    }
  }).catch(() => {});
})();
