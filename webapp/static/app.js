/* Bubble Drive Mini App. Vanilla JS, no build step.
   Auth: every API call sends Telegram's signed initData; the server verifies it. */
(() => {
  'use strict';
  const tg = window.Telegram && window.Telegram.WebApp;
  const initData = (tg && tg.initData) || '';
  const $ = (s, r = document) => r.querySelector(s);
  const view = $('#view');
  const scroller = $('#scroller');   // the page itself doesn't scroll (see app.css)
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const TABS = ['home', 'files', 'starred', 'profile'];
  let me = null;
  let tab = 'home';
  let prevTab = null;
  const fs = { folder: 0, data: null, sort: 'date', q: '', cat: null, results: null };
  let starred = [];
  const byId = new Map();          // every file we have seen, for the file sheet
  let folderCache = null;          // for the "move to" picker
  let sheetCtx = null;             // what the sheet is showing right now

  // ---- Telegram chrome ---------------------------------------------------------------------
  if (tg) {
    tg.ready();
    tg.expand();
    try { tg.setHeaderColor('#dceeff'); tg.setBackgroundColor('#ffffff'); } catch (_) {}
    try { tg.disableVerticalSwipes && tg.disableVerticalSwipes(); } catch (_) {}
    tg.BackButton.onClick(() => back());
  }
  const haptic = (kind = 'light') => { try { tg.HapticFeedback.impactOccurred(kind); } catch (_) {} };
  const notify = (kind) => { try { tg.HapticFeedback.notificationOccurred(kind); } catch (_) {} };

  // ---- helpers -----------------------------------------------------------------------------
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const icon = (id, cls = 'ic') => `<svg class="${cls}" aria-hidden="true"><use href="#i-${id}"/></svg>`;
  const plural = (n, a, b, c) => { const m10 = n % 10, m100 = n % 100; return m10 === 1 && m100 !== 11 ? a : m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? b : c; };
  const num = (v) => (v >= 100 || Number.isInteger(v) ? Math.round(v).toString() : v.toFixed(1)).replace('.', ',');
  function sizeParts(b) {
    for (const [u, k] of [['ГБ', 1024 ** 3], ['МБ', 1024 ** 2], ['КБ', 1024]]) if (b >= k) return [num(b / k), u];
    return [String(b), 'Б'];
  }
  const fmtSize = (b) => sizeParts(b).join(' ');
  const fmtDate = (ts) => new Date(ts * 1000).toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' }).replace('.', '');
  const fmtFull = (ts) => new Date(ts * 1000).toLocaleString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  const fmtDur = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

  const KIND = {
    photo: { icon: 'image', cls: 'k-photo', name: 'Фото' },
    video: { icon: 'video', cls: 'k-video', name: 'Видео' },
    animation: { icon: 'video', cls: 'k-video', name: 'GIF' },
    video_note: { icon: 'circle', cls: 'k-video', name: 'Кружок' },
    document: { icon: 'file', cls: 'k-document', name: 'Документ' },
    audio: { icon: 'music', cls: 'k-audio', name: 'Аудио' },
    voice: { icon: 'mic', cls: 'k-audio', name: 'Голосовое' },
  };
  const CATS = [
    { id: 'photo', name: 'Фото', icon: 'image', cls: 'k-photo', kinds: ['photo'] },
    { id: 'video', name: 'Видео', icon: 'video', cls: 'k-video', kinds: ['video', 'animation', 'video_note'] },
    { id: 'docs', name: 'Документы', icon: 'file', cls: 'k-document', kinds: ['document'] },
    { id: 'audio', name: 'Аудио', icon: 'music', cls: 'k-audio', kinds: ['audio', 'voice'] },
  ];

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      method: opts.method || 'GET',
      headers: { 'X-Init-Data': initData, 'Content-Type': 'application/json' },
      body: opts.body ? JSON.stringify(opts.body) : (opts.method === 'POST' ? '{}' : undefined),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || (res.status === 401 ? 'Открой приложение из бота в Telegram' : 'Ошибка сети'));
    return data;
  }
  const post = (path, body) => api(path, { method: 'POST', body });
  const remember = (list) => { list.forEach((f) => byId.set(f.id, f)); return list; };

  function toast(text) {
    const t = $('#toast');
    t.textContent = text;
    t.classList.remove('is-leaving');
    t.hidden = true;
    void t.offsetWidth;
    t.hidden = false;
    clearTimeout(toast.timer);
    clearTimeout(toast.hide);
    toast.timer = setTimeout(() => {
      t.classList.add('is-leaving');
      toast.hide = setTimeout(() => { t.hidden = true; t.classList.remove('is-leaving'); }, 220);
    }, 2400);
  }

  // ---- pieces -------------------------------------------------------------------------------
  function fileRow(f) {
    const k = KIND[f.kind] || KIND.document;
    const thumb = f.thumb ? `<img src="${esc(f.thumb)}" loading="lazy" decoding="async" alt="">` : icon(k.icon);
    const meta = [fmtSize(f.size), fmtDate(f.created_at)];
    if (f.duration) meta.push(fmtDur(f.duration));
    return `
      <button class="file" data-file="${f.id}" aria-label="${esc(f.name)}">
        <span class="thumb ${k.cls}">${thumb}</span>
        <span style="min-width:0"><span class="file__name" style="display:block">${esc(f.name)}</span>
          <span class="file__meta" style="display:block">${meta.join(' · ')}</span></span>
        <span class="file__flags">${f.starred ? icon('star') : ''}${f.share ? icon('link') : ''}</span>
      </button>`;
  }
  const fileList = (list) => `<div class="files">${remember(list).map(fileRow).join('')}</div>`;

  function emptyBox(title, text, extra = '') {
    return `<div class="empty"><p class="display">${title}</p><p class="muted">${text}</p>${extra}</div>`;
  }
  const uploadHow = () => `
    <div class="card stack">
      <span class="eyebrow">Как загрузить</span>
      <div class="step"><div class="step__n">01</div><div>
        <b>Отправь файл боту</b><p class="muted">Документы, фото, видео, музыку, голосовые. Можно сразу альбомом.</p></div></div>
      <div class="step"><div class="step__n">02</div><div>
        <b>Он сохранится в «${esc(me.upload.name)}»</b><p class="muted">Папку для загрузки можно сменить во вкладке «Файлы».</p></div></div>
      <div class="step"><div class="step__n">03</div><div>
        <b>Найди его здесь или в чате</b><p class="muted">Просто напиши боту название файла.</p></div></div>
      <button class="btn btn--primary btn--block" id="toChat">${icon('upload')}Загрузить через чат</button>
    </div>`;

  // ---- screens --------------------------------------------------------------------------------
  function home() {
    const q = me.quota;
    const pct = q.limit ? Math.min(1, q.used / q.limit) : 0;
    const [n, unit] = sizeParts(q.used);
    const kinds = me.kinds;
    const cat = (c) => {
      const agg = c.kinds.reduce((a, k) => ({ n: a.n + (kinds[k]?.n || 0), b: a.b + (kinds[k]?.bytes || 0) }), { n: 0, b: 0 });
      return `<button class="cat ${c.cls}" data-cat="${c.id}">${icon(c.icon)}
        <span><b>${agg.n}</b><small>${esc(c.name)} · ${fmtSize(agg.b)}</small></span></button>`;
    };
    return `
      <section class="hero">
        <p class="eyebrow">Занято</p>
        <h1 class="display hero__size">${n}</h1>
        <p class="display hero__unit">${unit}</p>
        <div class="meter ${pct >= 0.9 ? 'is-full' : ''}" role="progressbar" aria-label="Занято места" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(pct * 100)}"><i data-w="${pct}"></i></div>
        <p class="hero__of">из ${fmtSize(q.limit)} · ${q.premium_until ? 'Premium до ' + new Date(q.premium_until * 1000).toLocaleDateString('ru-RU') : 'бесплатный план'}</p>
        <button class="upload-chip" data-folder="${me.upload.id}">${icon('upload')}<span>Загрузка в: ${esc(me.upload.name)}</span></button>
      </section>
      ${pct >= 0.9 ? `<section class="band" style="padding-bottom:0"><div class="warn stack" style="margin:0">${icon('alert', 'ic warn__ic')}
        <span>Место почти закончилось: ${Math.round(pct * 100)}%. Удали ненужное или возьми Premium на 100 ГБ.</span>
        <button class="btn btn--primary" data-go="profile">Premium</button></div></section>` : ''}
      <section class="band stack">
        <div class="cats">${CATS.map(cat).join('')}</div>
      </section>
      <section class="band stack" style="padding-top:0">
        <div class="section-head"><span class="eyebrow">Недавние</span>
          ${me.recent.length ? '<button class="pill" data-go="files" style="min-height:36px">Все файлы</button>' : ''}</div>
        ${me.recent.length ? fileList(me.recent) : emptyBox('Пока пусто', 'Отправь боту любой файл, и он появится здесь.')}
      </section>
      <section class="band" style="padding-top:0">${uploadHow()}</section>`;
  }

  function filesHead() {
    const d = fs.data;
    const path = d ? d.path : [];
    const title = fs.cat ? CATS.find((c) => c.id === fs.cat).name : fs.q ? 'Поиск' : path.length ? path[path.length - 1].name : 'Мой диск';
    const crumbs = `<div class="crumbs" id="crumbs" ${fs.q || fs.cat ? 'hidden' : ''}>
        <button data-folder="0">Мой диск</button>${path.map((p) => `<button data-folder="${p.id}">${esc(p.name)}</button>`).join('')}</div>`;
    return `
      <section class="band band--sky">
        ${crumbs}
        <div class="title-row"><h1 class="display" id="ftitle">${esc(title)}</h1>
          ${fs.folder ? `<button class="round" id="folderMenu" aria-label="Действия с папкой" ${fs.q || fs.cat ? 'hidden' : ''}>${icon('dots')}</button>` : ''}</div>
        <div class="search" style="margin-top:16px">${icon('search')}
          <input id="q" type="search" placeholder="Поиск по всем файлам" value="${esc(fs.q)}" enterkeyhint="search" autocomplete="off">
          <button class="round" id="clearQ" aria-label="Сбросить" ${fs.q || fs.cat ? '' : 'hidden'}>${icon('x')}</button></div>
      </section>`;
  }

  function filesList() {
    if (fs.q || fs.cat) {
      const list = fs.results || [];
      return list.length ? fileList(list) : emptyBox('Ничего', fs.q ? `По запросу «${esc(fs.q)}» файлов нет.` : 'Здесь пока нет файлов.');
    }
    const d = fs.data;
    const here = d.id === me.upload.id;
    const folders = d.folders.map((f) => `
      <button class="folder f-c${f.id % 5}" data-folder="${f.id}">${icon('folder')}
        <span style="min-width:0;display:block"><b>${esc(f.name)}</b>
        <small>${f.files} ${plural(f.files, 'файл', 'файла', 'файлов')}${f.folders ? ` · ${f.folders} ${plural(f.folders, 'папка', 'папки', 'папок')}` : ''}</small></span></button>`).join('');
    const sorts = [['date', 'Дата'], ['name', 'Имя'], ['size', 'Размер']]
      .map(([k, v]) => `<button data-sort="${k}" aria-pressed="${fs.sort === k}">${v}</button>`).join('');
    return `
      <div class="section-head"><span class="eyebrow">Папки</span>
        <button class="pill pill--sm ${here ? 'is-on' : ''}" ${here ? 'disabled' : 'data-upload-here'}>
          ${icon(here ? 'check' : 'upload')}${here ? 'Загрузка сюда' : 'Загружать сюда'}</button></div>
      <div class="folders">${folders}
        <button class="folder folder--new" id="newFolder">${icon('folder-plus')}<span><b>Новая папка</b></span></button></div>
      <div class="section-head" style="margin-top:12px"><span class="eyebrow">Файлы · ${d.files.length}</span><div class="sort">${sorts}</div></div>
      ${d.files.length ? fileList(d.files) : emptyBox('Пусто', here ? 'Отправь файлы боту в чат: они окажутся здесь.' : 'Нажми «Загружать сюда» и отправь файлы боту.')}`;
  }

  const files = () => `${filesHead()}<section class="band stack" id="list">${filesList()}</section>`;

  function starredScreen() {
    return `
      <section class="band band--sky"><p class="eyebrow">Отмеченное</p>
        <h1 class="display">Избранное</h1></section>
      <section class="band stack">${starred.length ? fileList(starred)
        : emptyBox('Нет звёзд', 'Открой файл и нажми «Избранное», чтобы он был всегда под рукой.')}</section>`;
  }

  function profile() {
    const q = me.quota;
    const pct = q.limit ? Math.min(1, q.used / q.limit) : 0;
    const plans = me.plans.map((p, i) => `
      <button class="plan" data-plan="${esc(p.id)}" aria-label="${esc(p.title)}: ${p.stars} звёзд">
        ${p.badge ? `<span class="plan__badge">${esc(p.badge)}</span>` : ''}
        <span><span class="plan__title">${esc(p.title)}</span>
          <span class="plan__days" style="display:block">${p.gb}<small class="unit"> ГБ</small></span>
          <span class="plan__meta" style="display:block">${p.days} дн. · файлы до 2 ГБ</span></span>
        <span class="plan__price"><b>${p.stars} ★</b><small>Telegram Stars</small></span>
      </button>`).join('');
    const pays = me.payments.length ? me.payments.map((p) => `
      <div><span>Premium · ${esc((me.plans.find((x) => x.id === p.plan_id) || { title: p.plan_id }).title)}<br>
        <span class="muted" style="font-size:13px">${new Date(p.paid_at * 1000).toLocaleDateString('ru-RU')}</span></span><b>${p.stars} ★</b></div>`).join('')
      : '<div><span class="muted">Оплат пока нет</span></div>';
    return `
      <section class="band band--sky">
        <p class="eyebrow">Профиль</p>
        <h1 class="display" style="overflow-wrap:anywhere">${esc(me.user.name)}</h1>
        <p class="muted" style="margin:12px 0 0">ID ${me.user.id}</p>
      </section>
      <section class="band stack">
        <div class="card stack">
          <div class="section-head"><span class="eyebrow">Хранилище</span>
            ${q.premium_until ? `<span class="premium-badge">${icon('gem')}Premium</span>` : ''}</div>
          <div class="bignum">${fmtSize(q.used)} <span class="unit">из ${fmtSize(q.limit)}</span></div>
          <div class="meter"><i data-w="${pct}"></i></div>
          <p class="muted" style="margin:0;font-size:13px">${q.premium_until ? 'Premium активен до ' + new Date(q.premium_until * 1000).toLocaleDateString('ru-RU') + '. Продление добавит дни.' : `Бесплатно ${me.free_gb} ГБ. С Premium: 100 ГБ.`}</p>
        </div>
        <span class="eyebrow" id="recovery" style="margin-top:12px">ключ восстановления</span>
        <div class="card stack">
          ${me.recovery ? `<div class="key-row">${icon('key')}<span>Создан ${new Date(me.recovery.at * 1000).toLocaleDateString('ru-RU')}</span><code>…${esc(me.recovery.hint)}</code></div>
            <p class="muted" style="margin:0;font-size:13px">Потеряешь аккаунт Telegram — введи ключ в новом аккаунте, и файлы, папки и Premium перейдут туда.</p>
            <button class="btn btn--ghost btn--block" id="newKey">Создать новый ключ</button>`
          : `<p style="margin:0">Ключа пока нет. Создай его, чтобы не потерять файлы и Premium, если аккаунт Telegram станет недоступен.</p>
            <button class="btn btn--primary btn--block" id="newKey">${icon('key')}Создать ключ</button>`}
          <button class="btn btn--ghost btn--block" id="restoreBtn">Восстановить по ключу</button>
        </div>
        <span class="eyebrow" id="plans" style="margin-top:12px">Premium</span>
        <ul class="perks">
          <li>${icon('cloud')}100 ГБ вместо ${me.free_gb} ГБ</li>
          <li>${icon('bolt')}Файлы до 2 ГБ, папки без ограничений</li>
          <li>${icon('link')}Ссылки для друзей на любые файлы</li>
        </ul>
        <div class="plans-list">${plans}</div>
        <span class="eyebrow" style="margin-top:12px">История оплат</span>
        <div class="list">${pays}</div>
        <span class="eyebrow" style="margin-top:12px">Вопросы</span>
        <details><summary>Где хранятся мои файлы?</summary><p class="muted">На серверах Telegram, как всё, что ты отправляешь в чаты. Бот хранит только ссылки на них и названия, поэтому файлы до 2 ГБ сохраняются мгновенно.</p></details>
        <details><summary>Кто видит мои файлы?</summary><p class="muted">Только ты. Файл увидит другой человек, только если ты сам создашь для него ссылку. Её можно закрыть в любой момент.</p></details>
        <details><summary>Как скачать файл?</summary><p class="muted">Открой файл и нажми «Отправить в чат»: бот пришлёт его, и ты сохранишь его на устройство как обычно.</p></details>
        <details><summary>Что такое ключ восстановления?</summary><p class="muted">Длинный код, который переносит твоё облако на другой аккаунт Telegram. Мы храним только его отпечаток, поэтому показать ключ повторно невозможно: сохрани его в менеджере паролей или запиши. Не храни ключ в этом же Telegram и никому его не отправляй.</p></details>
        <details><summary>Что будет, если Premium закончится?</summary><p class="muted">Файлы останутся. Пока место занято больше бесплатного лимита, новые загрузки будут недоступны.</p></details>
        <button class="btn btn--ghost btn--block" id="supportBtn2">${icon('chat')}Написать в поддержку</button>
      </section>`;
  }

  // ---- render / navigation ---------------------------------------------------------------------
  // mode: 'screen' = full entrance, 'swap' = only the list changes, 'none' = silent update
  function render(mode = 'screen', { dir = null } = {}) {
    const animate = mode !== 'none' && !reduce;
    const d = dir ?? (prevTab ? Math.sign(TABS.indexOf(tab) - TABS.indexOf(prevTab)) : 0);
    const y = scroller.scrollTop;
    view.className = !animate ? '' : mode === 'swap' ? 'swap' : `anim${d < 0 ? ' dir-l' : d > 0 ? ' dir-r' : ''}`;
    view.innerHTML = { home, files, starred: starredScreen, profile }[tab]();
    if (mode === 'none') scroller.scrollTo(0, y);
    prevTab = tab;
    syncTabs();
    fillMeters(mode);
    updateBack();
  }

  // update the header in place (keeps the search field focused while typing)
  function syncHead() {
    const path = fs.data ? fs.data.path : [];
    const t = $('#ftitle');
    if (!t) return;
    t.textContent = fs.cat ? CATS.find((c) => c.id === fs.cat).name : fs.q ? 'Поиск' : path.length ? path[path.length - 1].name : 'Мой диск';
    $('#crumbs').hidden = Boolean(fs.q || fs.cat);
    if ($('#folderMenu')) $('#folderMenu').hidden = Boolean(fs.q || fs.cat);
    $('#clearQ').hidden = !(fs.q || fs.cat);
  }

  function renderList(mode = 'swap') {
    const list = $('#list');
    if (!list) return render(mode);
    syncHead();
    list.classList.remove('swap');
    list.innerHTML = filesList();
    if (mode === 'swap' && !reduce) { void list.offsetWidth; list.classList.add('swap'); }
    updateBack();
  }

  function fillMeters(mode) {
    view.querySelectorAll('.meter > i[data-w]').forEach((el) => {
      if (mode === 'screen' && !reduce) requestAnimationFrame(() => requestAnimationFrame(() => el.style.setProperty('--w', el.dataset.w)));
      else { el.style.transition = 'none'; el.style.setProperty('--w', el.dataset.w); }
    });
  }

  function syncTabs() {
    const i = TABS.indexOf(tab);
    $('.tabs__pill').style.transform = `translateX(calc(${i} * (100% + 8px)))`;
    document.querySelectorAll('.tab').forEach((b) => {
      b.classList.toggle('is-active', b.dataset.tab === tab);
      b.setAttribute('aria-current', b.dataset.tab === tab ? 'page' : 'false');
    });
  }

  function updateBack() {
    if (!tg) return;
    const show = !$('#sheet').hidden || (tab === 'files' && (fs.folder || fs.q || fs.cat));
    show ? tg.BackButton.show() : tg.BackButton.hide();
  }

  function back() {
    if (!$('#sheet').hidden) return closeSheet();
    if (tab !== 'files') return;
    if (fs.q || fs.cat) return clearSearch();
    if (fs.folder) {
      const path = fs.data.path;
      return openFolder(path.length > 1 ? path[path.length - 2].id : 0, -1);
    }
  }

  async function go(next) {
    if (next === tab) {
      if (next === 'files' && (fs.folder || fs.q || fs.cat)) { fs.q = ''; fs.cat = null; return openFolder(0, -1); }
      return;
    }
    haptic();
    const from = tab;
    tab = next;
    syncTabs();
    scroller.scrollTo(0, 0);
    try {
      if (next === 'files' && !fs.data) fs.data = await api(`/api/folder/${fs.folder}?sort=${fs.sort}`);
      if (next === 'starred') starred = (await api('/api/files?starred=1')).files;
    } catch (e) { toast(e.message); }
    if (tab !== next) return;            // the user already tapped elsewhere
    prevTab = from;
    requestAnimationFrame(() => render());
  }

  async function openFolder(id, dir = 1) {
    try {
      const data = await api(`/api/folder/${id}?sort=${fs.sort}`);
      fs.folder = id; fs.data = data; fs.q = ''; fs.cat = null; fs.results = null;
      if (tab !== 'files') { prevTab = tab; tab = 'files'; scroller.scrollTo(0, 0); return render(); }
      haptic();
      scroller.scrollTo(0, 0);
      render('screen', { dir });
    } catch (e) { toast(e.message); }
  }

  async function refreshFolder() {
    if (!fs.data) return;
    fs.data = await api(`/api/folder/${fs.folder}?sort=${fs.sort}`);
  }

  async function refreshMe() {
    me = await api('/api/me');
  }

  async function runSearch() {
    const q = fs.q, cat = fs.cat;
    const kinds = cat ? CATS.find((c) => c.id === cat).kinds.join(',') : '';
    const res = await api(`/api/files?q=${encodeURIComponent(q)}&kind=${kinds}`);
    if (q !== fs.q || cat !== fs.cat) return;   // stale response
    fs.results = res.files;
    renderList();
  }

  function clearSearch() {
    fs.q = ''; fs.cat = null; fs.results = null;
    const input = $('#q');
    if (input) input.value = '';
    renderList();
  }

  // ---- events -----------------------------------------------------------------------------------
  document.addEventListener('click', async (ev) => {
    const el = ev.target.closest('button');
    if (!el || el.disabled) return;
    const ds = el.dataset;
    if (ds.tab) return go(ds.tab);
    if (ds.go) return go(ds.go);
    if (ds.folder !== undefined && !el.closest('.sheet')) return openFolder(Number(ds.folder), 1);
    if (ds.file) return openFile(Number(ds.file));
    if (ds.cat) {
      fs.cat = ds.cat; fs.q = ''; fs.results = null;
      if (!fs.data) fs.data = await api(`/api/folder/${fs.folder}?sort=${fs.sort}`).catch(() => null);
      prevTab = tab; tab = 'files'; scroller.scrollTo(0, 0);
      render();
      return runSearch().catch((e) => toast(e.message));
    }
    if (ds.sort) { fs.sort = ds.sort; haptic(); await refreshFolder().catch(() => {}); return renderList(); }
    if (ds.plan) return openPlan(ds.plan);
    if (ds.uploadHere !== undefined) return setUpload(fs.folder);
    if (ds.act) return fileAction(ds.act, el);
    if (ds.pick !== undefined) return pickMove(Number(ds.pick));
    switch (el.id) {
      case 'newKey': return newKeyFlow();
      case 'restoreBtn': return restoreSheet();
      case 'clearQ': return clearSearch();
      case 'newFolder': return newFolderSheet();
      case 'folderMenu': return folderMenu();
      case 'toChat': return tg ? tg.close() : null;
      case 'supportBtn': case 'supportBtn2': return support();
      case 'sheetClose': return closeSheet();
    }
  });
  $('#scrim').addEventListener('click', () => closeSheet());

  let searchTimer = null;
  document.addEventListener('input', (ev) => {
    if (ev.target.id !== 'q') return;
    fs.q = ev.target.value.trim().slice(0, 64);
    fs.cat = null;
    clearTimeout(searchTimer);
    if (!fs.q) { fs.results = null; searchTimer = setTimeout(() => renderList(), 200); return; }
    searchTimer = setTimeout(() => runSearch().catch((e) => toast(e.message)), 250);
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && ev.target.id === 'q') ev.target.blur();
    if (ev.key === 'Enter' && ev.target.dataset.submit) { ev.preventDefault(); $(`#${ev.target.dataset.submit}`)?.click(); }
  });

  function support() {
    if (me && me.support) return tg ? tg.openTelegramLink(`https://t.me/${me.support}`) : null;
    toast('Напиши в чат с ботом: тебе ответят');
  }

  async function setUpload(id) {
    try {
      me.upload = await post('/api/upload-folder', { id });
      notify('success');
      toast(`Файлы из чата будут сохраняться в «${me.upload.name}»`);
      if (tab === 'files' && !fs.q && !fs.cat) renderList('none');
    } catch (e) { toast(e.message); }
  }

  // ---- sheet ----------------------------------------------------------------------------------------
  function openSheet(html, ctx = null) {
    const sheet = $('#sheet'), scrim = $('#scrim');
    sheet.getAnimations().forEach((a) => a.cancel());
    scrim.getAnimations().forEach((a) => a.cancel());
    sheet.classList.remove('is-closing');
    scrim.classList.remove('is-closing');
    sheet.style.transform = '';
    scrim.style.opacity = '';
    sheet.innerHTML = '<div class="sheet__grab" aria-hidden="true"></div>' + html;
    sheetCtx = ctx;
    const wasOpen = !sheet.hidden;
    sheet.hidden = false;
    scrim.hidden = false;
    if (wasOpen) sheet.style.animation = 'none';
    else sheet.style.animation = '';
    updateBack();
  }

  function closeSheet() {
    const sheet = $('#sheet'), scrim = $('#scrim');
    if (sheet.hidden || sheet.classList.contains('is-closing')) return;
    sheetCtx = null;
    const end = () => {
      sheet.hidden = true;
      scrim.hidden = true;
      sheet.classList.remove('is-closing');
      scrim.classList.remove('is-closing');
      sheet.style.transform = '';
      scrim.style.opacity = '';
      updateBack();
    };
    if (reduce) return end();
    sheet.classList.add('is-closing');
    scrim.classList.add('is-closing');
    const from = getComputedStyle(sheet).transform;
    sheet.animate([{ transform: from === 'none' ? 'translateY(0)' : from }, { transform: 'translateY(100%)' }],
      { duration: 260, easing: 'cubic-bezier(.4,0,.9,.6)', fill: 'forwards' });
    scrim.animate([{ opacity: getComputedStyle(scrim).opacity }, { opacity: 0 }], { duration: 260, fill: 'forwards' })
      .onfinish = end;
  }

  (() => {   // swipe the sheet down to dismiss
    const sheet = $('#sheet'), scrim = $('#scrim');
    let drag = null;
    sheet.addEventListener('touchstart', (e) => {
      if (sheet.scrollTop > 0 || sheet.classList.contains('is-closing') || e.target.closest('input, .picker')) return;
      drag = { y: e.touches[0].clientY, dy: 0, t: performance.now() };
      sheet.style.transition = 'none';
    }, { passive: true });
    sheet.addEventListener('touchmove', (e) => {
      if (!drag) return;
      drag.dy = Math.max(0, e.touches[0].clientY - drag.y);
      sheet.style.transform = `translateY(${drag.dy}px)`;
      scrim.style.opacity = String(Math.max(0, 1 - drag.dy / 420));
    }, { passive: true });
    sheet.addEventListener('touchend', () => {
      if (!drag) return;
      const v = drag.dy / Math.max(1, performance.now() - drag.t);
      const far = drag.dy > 110 || (v > 0.5 && drag.dy > 30);
      drag = null;
      if (far) { haptic('light'); return closeSheet(); }
      sheet.style.transition = 'transform .4s var(--out)';
      sheet.style.transform = '';
      scrim.style.opacity = '';
    });
  })();

  const sheetHead = (title) => `<div class="sheet__head"><h2 class="h2" id="sheetTitle" style="overflow-wrap:anywhere">${esc(title)}</h2>
    <button class="round" id="sheetClose" aria-label="Закрыть">${icon('x')}</button></div>`;

  // ---- file sheet -----------------------------------------------------------------------------------
  function fileSheetHtml(f) {
    const k = KIND[f.kind] || KIND.document;
    const img = f.preview || f.thumb;
    const preview = img ? `<div class="preview"><img src="${esc(img)}" alt=""></div>`
      : `<div class="preview ${k.cls}">${icon(k.icon)}</div>`;
    const rows = [['Размер', fmtSize(f.size)], ['Тип', k.name + (f.mime ? ` · ${f.mime}` : '')], ['Добавлен', fmtFull(f.created_at)]];
    if (f.duration) rows.push(['Длительность', fmtDur(f.duration)]);
    if (f.width && f.height) rows.push(['Размеры', `${f.width}×${f.height}`]);
    if (f.share) rows.push(['Открытий по ссылке', String(f.share_views)]);
    return `${preview}${sheetHead(f.name)}
      <dl class="meta-grid">${rows.map(([a, b]) => `<dt>${a}</dt><dd>${esc(b)}</dd>`).join('')}</dl>
      <button class="btn btn--primary btn--block" data-act="send" style="margin-top:16px">${icon('send')}Отправить в чат</button>
      <div class="actions" style="grid-template-columns:repeat(5,1fr)">
        <button class="act ${f.share ? 'is-on' : ''}" data-act="share">${icon('link')}Ссылка</button>
        <button class="act" data-act="rename">${icon('edit')}Имя</button>
        <button class="act" data-act="move">${icon('move')}Папка</button>
        <button class="act ${f.starred ? 'is-on' : ''}" data-act="star">${icon('star')}${f.starred ? 'В избр.' : 'Избранное'}</button>
        <button class="act act--danger" data-act="delete">${icon('trash')}Удалить</button>
      </div>
      <div id="extra"></div>`;
  }

  async function openFile(id) {
    haptic();
    let f = byId.get(id);
    if (!f) {
      try { f = await api(`/api/file/${id}`); byId.set(id, f); } catch (e) { return toast(e.message); }
    }
    openSheet(fileSheetHtml(f), { type: 'file', id });
  }

  function refreshFileSheet(f, extraHtml = '') {
    byId.set(f.id, f);
    if (sheetCtx?.type !== 'file' || sheetCtx.id !== f.id) return;
    const sheet = $('#sheet');
    const st = sheet.scrollTop;
    openSheet(fileSheetHtml(f), sheetCtx);
    $('#extra').innerHTML = extraHtml;
    sheet.scrollTop = st;
  }

  // keep lists in sync after a change to one file
  function patchLists(f, removed = false) {
    const upd = (list) => (removed ? list.filter((x) => x.id !== f.id) : list.map((x) => (x.id === f.id ? f : x)));
    if (fs.data) fs.data.files = upd(fs.data.files);
    if (fs.results) fs.results = upd(fs.results);
    starred = removed || !f.starred ? starred.filter((x) => x.id !== f.id) : upd(starred);
    if (me) me.recent = upd(me.recent);
    render('none');
  }

  const shareBox = (f) => `
    <div class="card stack" style="margin-top:12px;padding:16px">
      <span class="eyebrow">Ссылка для друга</span>
      <div class="link-box"><code>${esc(f.share)}</code>
        <button class="round" data-act="copy" aria-label="Скопировать ссылку">${icon('copy')}</button></div>
      <p class="muted" style="margin:0;font-size:13px">Друг откроет бота и получит файл. Открытий: ${f.share_views}.</p>
      <div class="row"><button class="btn btn--primary" data-act="forward">${icon('send')}Переслать</button>
        <button class="btn btn--ghost" data-act="unshare">Закрыть</button></div>
    </div>`;

  async function fileAction(act, el) {
    if (sheetCtx?.type !== 'file') return;
    const id = sheetCtx.id;
    const f = byId.get(id);
    const extra = $('#extra');
    try {
      switch (act) {
        case 'send':
          el.disabled = true;
          await post(`/api/file/${id}/send`);
          notify('success');
          toast('Отправил в чат с ботом');
          el.disabled = false;
          return;
        case 'share': {
          const nf = f.share ? f : await post(`/api/file/${id}/share`);
          haptic();
          refreshFileSheet(nf, shareBox(nf));
          patchLists(nf);
          $('#extra').firstElementChild?.scrollIntoView({ block: 'nearest', behavior: reduce ? 'auto' : 'smooth' });
          return;
        }
        case 'copy':
          await navigator.clipboard.writeText(f.share);
          el.innerHTML = icon('check', 'ic is-done');
          notify('success');
          return toast('Ссылка скопирована');
        case 'forward':
          if (tg) tg.openTelegramLink(`https://t.me/share/url?url=${encodeURIComponent(f.share)}&text=${encodeURIComponent(f.name)}`);
          return;
        case 'unshare': {
          const nf = await post(`/api/file/${id}/unshare`);
          toast('Ссылка закрыта');
          refreshFileSheet(nf);
          return patchLists(nf);
        }
        case 'rename':
          extra.innerHTML = `<div class="field"><input id="newName" value="${esc(f.name)}" maxlength="120" data-submit="saveName" aria-label="Новое имя">
            <button class="btn btn--primary" id="saveName" data-act="saveName">${icon('check')}</button></div>`;
          $('#newName').focus();
          $('#newName').select();
          return;
        case 'saveName': {
          const nf = await post(`/api/file/${id}/rename`, { name: $('#newName').value });
          notify('success');
          refreshFileSheet(nf);
          return patchLists(nf);
        }
        case 'move': {
          folderCache = (await api('/api/folders')).folders;
          extra.innerHTML = `<div class="picker" role="list">${pickerHtml(f.folder_id)}</div>`;
          extra.scrollIntoView({ block: 'nearest', behavior: reduce ? 'auto' : 'smooth' });
          return;
        }
        case 'star': {
          const nf = await post(`/api/file/${id}/star`, { on: !f.starred });
          haptic('medium');
          refreshFileSheet(nf);
          return patchLists(nf);
        }
        case 'delete':
          if (!el.classList.contains('is-armed')) {
            el.classList.add('is-armed');
            el.lastChild.textContent = 'Точно?';
            haptic('medium');
            clearTimeout(fileAction.disarm);
            fileAction.disarm = setTimeout(() => { el.classList.remove('is-armed'); el.lastChild.textContent = 'Удалить'; }, 3000);
            return;
          }
          {
            const r = await post(`/api/file/${id}/delete`);
            me.quota = r.quota;
            byId.delete(id);
            notify('success');
            closeSheet();
            toast(`«${f.name}» удалён`);
            if (fs.data) fs.data.folders = fs.data.folders;   // counts refresh lazily on next open
            return patchLists(f, true);
          }
      }
    } catch (e) {
      el.disabled = false;
      toast(e.message);
    }
  }

  // folder tree for "move to"
  function pickerHtml(current) {
    const kids = new Map();
    (folderCache || []).forEach((f) => { if (!kids.has(f.parent_id)) kids.set(f.parent_id, []); kids.get(f.parent_id).push(f); });
    const rows = [`<button data-pick="0" aria-current="${current === 0}">${icon('home')}<span>Мой диск</span></button>`];
    const walk = (pid, depth) => (kids.get(pid) || []).forEach((f) => {
      rows.push(`<button data-pick="${f.id}" aria-current="${current === f.id}" style="padding-left:${12 + depth * 18}px">${icon('folder')}<span>${esc(f.name)}</span></button>`);
      if (depth < 8) walk(f.id, depth + 1);
    });
    walk(0, 0);
    return rows.join('');
  }

  async function pickMove(folder) {
    const id = sheetCtx?.id;
    if (!id) return;
    try {
      const nf = await post(`/api/file/${id}/move`, { folder });
      const name = folder ? (folderCache.find((x) => x.id === folder) || {}).name : 'Мой диск';
      notify('success');
      toast(`Перемещён в «${name}»`);
      byId.set(id, nf);
      await refreshFolder();
      refreshFileSheet(nf);
      render('none');
    } catch (e) { toast(e.message); }
  }

  // ---- folders ---------------------------------------------------------------------------------------
  function newFolderSheet() {
    haptic();
    openSheet(`${sheetHead('Новая папка')}
      <div class="field"><input id="folderName" maxlength="64" placeholder="Например, Документы" data-submit="createFolder" aria-label="Название папки">
        <button class="btn btn--primary" id="createFolder">${icon('check')}</button></div>`, { type: 'new' });
    $('#folderName').focus();
    $('#createFolder').onclick = async () => {
      try {
        await post('/api/folders', { parent: fs.folder, name: $('#folderName').value });
        notify('success');
        closeSheet();
        await refreshFolder();
        renderList();
      } catch (e) { toast(e.message); }
    };
  }

  function folderMenu() {
    const cur = fs.data.path[fs.data.path.length - 1];
    haptic();
    openSheet(`${sheetHead(cur.name)}
      <div class="picker">
        <button id="fmUpload">${icon('upload')}<span>Сохранять сюда файлы из чата</span></button>
        <button id="fmRename">${icon('edit')}<span>Переименовать</span></button>
        <button id="fmDelete" class="danger-text">${icon('trash')}<span>Удалить папку</span></button>
      </div><div id="extra"></div>`, { type: 'folder' });
    $('#fmUpload').onclick = () => { closeSheet(); setUpload(cur.id); };
    $('#fmRename').onclick = () => {
      $('#extra').innerHTML = `<div class="field"><input id="fName" value="${esc(cur.name)}" maxlength="64" data-submit="fSave" aria-label="Новое название">
        <button class="btn btn--primary" id="fSave">${icon('check')}</button></div>`;
      $('#fName').focus();
      $('#fSave').onclick = async () => {
        try {
          await post(`/api/folders/${cur.id}/rename`, { name: $('#fName').value });
          notify('success');
          closeSheet();
          await refreshFolder();
          if (me.upload.id === cur.id) me.upload.name = $('#fName')?.value || me.upload.name;
          render('none');
        } catch (e) { toast(e.message); }
      };
    };
    $('#fmDelete').onclick = async () => {
      try {
        const c = await api(`/api/folders/${cur.id}/count`);
        const total = c.files + c.folders;
        $('#extra').innerHTML = `<div class="warn stack">${icon('alert', 'ic warn__ic')}
          <b>Удалить «${esc(cur.name)}»${total ? ' со всем содержимым' : ''}?</b>
          <span>${total ? `Внутри ${c.files} ${plural(c.files, 'файл', 'файла', 'файлов')} (${fmtSize(c.bytes)}) и ${c.folders} ${plural(c.folders, 'папка', 'папки', 'папок')}. ` : 'Папка пустая. '}Это нельзя отменить.</span>
          <button class="btn btn--danger btn--block" id="fDel">${icon('trash')}Удалить${total ? ` ${total} ${plural(total, 'объект', 'объекта', 'объектов')}` : ''}</button></div>`;
        $('#fDel').onclick = async () => {
          try {
            await post(`/api/folders/${cur.id}/delete`, { confirm: total });
            notify('success');
            closeSheet();
            await refreshMe();
            const path = fs.data.path;
            openFolder(path.length > 1 ? path[path.length - 2].id : 0, -1);
            toast('Папка удалена');
          } catch (e) { toast(e.message); }
        };
      } catch (e) { toast(e.message); }
    };
  }

  // ---- recovery key -----------------------------------------------------------------------------------
  function newKeyFlow() {
    haptic();
    if (!me.recovery) return createKey();
    openSheet(`${sheetHead('Новый ключ')}
      <div class="warn stack" style="margin:0">${icon('alert', 'ic warn__ic')}
        <span>Старый ключ (…${esc(me.recovery.hint)}) сразу перестанет работать. Продолжить?</span></div>
      <button class="btn btn--primary btn--block" id="keyGo" style="margin-top:15px">Создать новый ключ</button>`, { type: 'key' });
    $('#keyGo').onclick = createKey;
  }

  async function createKey() {
    try {
      const { key } = await post('/api/recovery');
      notify('success');
      await refreshMe();
      showKey(key, 'Ключ восстановления');
      if (tab === 'profile') render('none');
    } catch (e) { toast(e.message); }
  }

  function showKey(key, title) {
    openSheet(`${sheetHead(title)}
      <p class="muted" style="margin:0 0 15px">Ключ показывается один раз. Сохрани его в менеджере паролей или запиши на бумаге. Не храни его в этом же Telegram.</p>
      <div class="keybox" id="keyText">${esc(key)}</div>
      <div class="row" style="margin-top:15px"><button class="btn btn--ghost" id="keyCopy">${icon('copy')}Скопировать</button></div>
      <label class="check"><input type="checkbox" id="keySaved"><span>Я сохранил ключ в надёжном месте</span></label>
      <button class="btn btn--primary btn--block" id="keyDone" disabled>Готово</button>`, { type: 'key' });
    $('#keyCopy').onclick = async (ev) => {
      const b = ev.currentTarget;
      try { await navigator.clipboard.writeText(key); notify('success'); toast('Ключ скопирован'); b.innerHTML = `${icon('check')}Скопировано`; }
      catch (_) { toast('Выдели ключ и скопируй вручную'); }
    };
    $('#keySaved').onchange = (ev) => { $('#keyDone').disabled = !ev.target.checked; };
    $('#keyDone').onclick = () => closeSheet();
  }

  function restoreSheet() {
    haptic();
    openSheet(`${sheetHead('Восстановить по ключу')}
      <p class="muted" style="margin:0 0 15px">Введи ключ от старого аккаунта. Сначала покажем, что найдено, и только после подтверждения перенесём.</p>
      <textarea class="keyinput" id="keyIn" placeholder="BD-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX" autocomplete="off" autocapitalize="characters" spellcheck="false" aria-label="Ключ восстановления"></textarea>
      <button class="btn btn--primary btn--block" id="keyCheck" style="margin-top:15px">Проверить ключ</button>
      <div id="extra"></div>`, { type: 'restore' });
    $('#keyCheck').onclick = async (ev) => {
      const btn = ev.currentTarget;
      const key = $('#keyIn').value;
      btn.disabled = true;
      try {
        const p = await post('/api/restore/preview', { key });
        haptic('medium');
        const prem = p.premium_until ? `Premium до ${new Date(p.premium_until * 1000).toLocaleDateString('ru-RU')}` : 'без Premium';
        $('#extra').innerHTML = `
          <div class="summary">
            <div><b>${p.files}</b><small>${plural(p.files, 'файл', 'файла', 'файлов')}</small></div>
            <div><b>${p.folders}</b><small>${plural(p.folders, 'папка', 'папки', 'папок')}</small></div>
            <div><b>${sizeParts(p.bytes)[0]}</b><small>${sizeParts(p.bytes)[1]}</small></div>
            <div><b>${p.payments}</b><small>${plural(p.payments, 'оплата', 'оплаты', 'оплат')} · ${prem}</small></div>
          </div>
          <div class="warn stack">${icon('alert', 'ic warn__ic')}
            <span>Всё перейдёт на этот аккаунт, а старый потеряет доступ. Если здесь уже есть файлы, восстановленные лягут в отдельную папку.</span></div>
          <button class="btn btn--primary btn--block" id="keyApply" style="margin-top:15px">Перенести сюда</button>`;
        $('#extra').scrollIntoView({ block: 'nearest', behavior: reduce ? 'auto' : 'smooth' });
        $('#keyApply').onclick = async (e2) => {
          const b2 = e2.currentTarget;
          b2.disabled = true;
          try {
            const r = await post('/api/restore', { key });
            notify('success');
            await refreshMe();
            fs.data = null; fs.folder = 0; starred = [];
            prevTab = null; tab = 'home';
            scroller.scrollTo(0, 0);
            render();
            celebrate();
            showKey(r.key, 'Готово! Твой новый ключ');
            toast(`Перенесено файлов: ${r.files}${r.into ? ` · в папку «${r.into.name}»` : ''}`);
          } catch (err) { b2.disabled = false; toast(err.message); }
        };
      } catch (e) { toast(e.message); }
      btn.disabled = false;
    };
  }

  // ---- premium ---------------------------------------------------------------------------------------
  function openPlan(id) {
    const p = me.plans.find((x) => x.id === id);
    if (!p) return;
    haptic();
    openSheet(`${sheetHead(`Premium · ${p.title}`)}
      <p class="muted" style="margin:0 0 16px">${p.gb} ГБ на ${p.days} дн. Если Premium уже есть, дни добавятся к текущему сроку.</p>
      <button class="method" id="payStars"><span class="method__ic">${icon('star')}</span>
        <span>Telegram Stars</span><span>${p.stars} ★</span></button>
      ${me.demo ? `<button class="method" id="payDemo" style="margin-top:8px"><span class="method__ic">${icon('bolt')}</span>
        <span>Демо-оплата</span><span>0 ★</span></button>
        <p class="muted" style="font-size:13px;margin:16px 0 0">Демо-режим: можно включить Premium без списания звёзд.</p>` : ''}`, { type: 'plan' });
    $('#payStars').onclick = (ev) => pay(p.id, false, ev.currentTarget);
    if (me.demo) $('#payDemo').onclick = (ev) => pay(p.id, true, ev.currentTarget);
  }

  async function pay(planId, demo, btn) {
    btn.disabled = true;
    try {
      const o = await post('/api/order', { plan: planId });
      if (demo) { await post(`/api/order/${o.id}/demo`); return paidDone(); }
      if (!tg) { btn.disabled = false; return toast('Оплата доступна только в Telegram'); }
      tg.openInvoice(o.url, (status) => {
        btn.disabled = false;
        if (status === 'paid') waitPaid(o.id);
        else if (status === 'failed') toast('Оплата не прошла');
      });
    } catch (e) { btn.disabled = false; toast(e.message); }
  }

  async function waitPaid(id) {
    for (let i = 0; i < 40; i++) {
      try { if ((await api(`/api/order/${id}`)).status === 'paid') return paidDone(); } catch (_) {}
      await new Promise((r) => setTimeout(r, 1500));
    }
  }

  async function paidDone() {
    closeSheet();
    notify('success');
    await refreshMe();
    prevTab = null;
    tab = 'home';
    scroller.scrollTo(0, 0);
    render();
    celebrate();
    toast('Premium включён!');
  }

  function celebrate() {
    if (reduce) return;
    const colors = ['#0a0a0a', '#737373', '#d4d4d4', '#171717'];   // monochrome: colour is rationed
    const box = document.createElement('div');
    box.className = 'confetti';
    document.body.append(box);
    for (let n = 0; n < 40; n++) {
      const p = document.createElement('i');
      const size = 8 + Math.random() * 12;
      p.style.width = `${size}px`;
      p.style.height = `${Math.random() < 0.5 ? size : 2}px`;
      p.style.background = colors[n % colors.length];
      box.append(p);
      const a = (-90 + (Math.random() - 0.5) * 140) * Math.PI / 180;
      const v = 220 + Math.random() * 260;
      const x = Math.cos(a) * v, y = Math.sin(a) * v, r = (Math.random() - 0.5) * 720;
      p.animate([
        { transform: 'translate(-50%, 0) scale(.3)', opacity: 1 },
        { transform: `translate(calc(-50% + ${x}px), ${y}px) rotate(${r / 2}deg) scale(1)`, opacity: 1, offset: 0.35 },
        { transform: `translate(calc(-50% + ${x * 1.3}px), ${y + 640}px) rotate(${r}deg) scale(.9)`, opacity: 0 },
      ], { duration: 1500 + Math.random() * 700, easing: 'cubic-bezier(.2,.6,.4,1)', fill: 'forwards' });
    }
    setTimeout(() => box.remove(), 2400);
  }

  // ---- boot ---------------------------------------------------------------------------------------------
  async function boot() {
    try {
      me = await api('/api/me');
      $('#brand').textContent = me.brand;
      const open = new URLSearchParams(location.search).get('open') || '';
      if (open === 'premium' || open === 'restore') tab = 'profile';
      render();
      if (open === 'premium') setTimeout(() => $('#plans')?.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth' }), 350);
      if (/^f\d+$/.test(open)) openFile(Number(open.slice(1)));
      if (open === 'restore') restoreSheet();
    } catch (e) {
      view.innerHTML = `<section class="band"><div class="card stack"><b>Не получилось загрузить</b>
        <p class="muted" style="margin:0">${esc(e.message)}</p>
        <button class="btn btn--primary" onclick="location.reload()">Повторить</button></div></section>`;
    }
  }
  boot();
})();
