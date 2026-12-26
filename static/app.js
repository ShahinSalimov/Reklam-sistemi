const view = document.getElementById('view');
let timer, current;

// istifadəçi mətni yalnız mətn kimi əlavə olunur (innerHTML yoxdur)
function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith('on')) el[k] = v;
    else if (k === 'class') el.className = v;
    else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat().filter(x => x !== null && x !== false && x !== undefined));
  return el;
}
function toast(msg) {
  const box = document.getElementById('toast');
  box.textContent = msg; box.style.display = 'block';
  clearTimeout(box._h); box._h = setTimeout(() => box.style.display = 'none', 4000);
}
async function api(path, opts = {}) {
  if (opts.json) { opts.body = JSON.stringify(opts.json); opts.headers = {'Content-Type': 'application/json'}; }
  const r = await fetch('/api/' + path, opts);
  if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error(t(e.detail) || t('Xəta') + ' ' + r.status); }
  return r.json();
}
const guard = fn => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message); } };
const list = s => s.split(',').map(x => x.trim()).filter(Boolean);
const field = (label, el) => [h('label', {}, t(label)), el];
const option = (v, text, sel) => h('option', {value: v, selected: v === sel}, t(text));
const title = text => h('h1', {}, t(text));
const bigButton = (text, onclick) => h('button', {class: 'main', onclick}, t(text));

async function uploadAsset(file) {
  const fd = new FormData(); fd.append('file', file);
  return (await api('assets', {method: 'POST', body: fd})).id;
}
async function uploadVideo(file, bar) {
  const {id} = await api('uploads', {method: 'POST'});
  const step = 4 * 1024 * 1024;
  let offset = 0, fails = 0;
  while (offset < file.size) {
    try {
      offset = (await api(`uploads/${id}?offset=${offset}`, {method: 'PUT', body: file.slice(offset, offset + step)})).offset;
      fails = 0; bar.value = offset / file.size;
    } catch (e) {  // internet kəsildi: gözlə və qaldığı yerdən davam et
      if (++fails > 60) throw e;
      await new Promise(r => setTimeout(r, 3000));
      offset = (await api('uploads/' + id).catch(() => ({offset}))).offset;
    }
  }
  return id;
}

const tabs = {
  async new() {
    const clients = await api('clients');
    const file = h('input', {type: 'file', accept: 'video/*'});
    const name = h('input', {placeholder: t('Məsələn: Salon endirimi')});
    const client = h('select', {}, option('', 'Müştəri seçilməyib'), clients.map(c => h('option', {value: c.id}, c.name)));
    const format = h('select', {}, option('9:16', '9:16 (Reels, TikTok)'), option('16:9', '16:9 (üfüqi)'));
    const fit = h('select', {}, option('blur', 'Tam görünsün, kənar bulanıq'), option('crop', 'Ekranı doldursun (kəsilir)'));
    const lang = h('select', {}, option('az', 'Azərbaycan', LANG), h('option', {value: 'ru', selected: LANG === 'ru'}, 'Русский'), option('', 'Avtomatik'));
    const bar = h('progress', {value: 0, max: 1});
    const go = bigButton('Yüklə və hazırla', guard(async () => {
      if (!file.files[0]) return toast(t('Əvvəlcə video seçin'));
      go.disabled = true;
      try {
        const upload = await uploadVideo(file.files[0], bar);
        const p = await api('projects', {method: 'POST', json: {upload, title: name.value, client: client.value,
          format: format.value, fit: fit.value, language: lang.value}});
        openProject(p.id);
      } finally { go.disabled = false; }
    }));
    view.replaceChildren(title('Yeni video'), ...field('Video', file), ...field('Ad', name), ...field('Müştəri', client),
      ...field('Format', format), ...field('Kadr', fit), ...field('Danışıq dili', lang), go, bar);
  },

  async list() {
    const items = await api('projects');
    const names = {preparing: 'hazırlanır', ready: 'yoxlama gözləyir', rendering: 'render olunur', done: 'hazırdır', error: 'xəta'};
    view.replaceChildren(title('Videolar'), ...items.map(p =>
      h('button', {class: 'main', onclick: () => openProject(p.id)}, `${p.title} · ${p.format} · ${t(names[p.status])}`)),
      items.length ? '' : h('p', {class: 'muted'}, t('Hələ video yoxdur.')));
  },

  async orders() {
    const [{items, report}, clients] = await Promise.all([api('orders'), api('clients')]);
    const names = Object.fromEntries(clients.map(c => [c.id, c.name]));
    const statuses = [['yeni', 'Yeni'], ['hazirlanir', 'Hazırlanır'], ['hazir', 'Hazırdır'], ['paylasilib', 'Paylaşılıb']];
    const name = h('input'), price = h('input', {type: 'number', min: 0, inputmode: 'decimal'});
    const client = h('select', {}, option('', 'Müştəri seçilməyib'), clients.map(c => h('option', {value: c.id}, c.name)));
    const deadline = h('input', {type: 'date'}), publish = h('input', {type: 'date'});
    const change = (o, body) => guard(async () => { await api('orders/' + o.id, {method: 'PUT', json: body}); show('orders'); })();
    const money = (label, value) => h('div', {class: 'card grow'}, h('div', {class: 'muted'}, t(label)), h('strong', {}, String(value)));
    view.replaceChildren(title('Sifarişlər'),
      h('div', {class: 'row'}, money('Bu ay gəlir (AZN)', report.income), money('Ödənilməyib (AZN)', report.unpaid),
        money('Gözləyən', report.pending), money('Paylaşmağa hazır', report.ready)),
      ...field('Sifarişin adı', name), ...field('Müştəri', client), ...field('Qiymət (AZN)', price),
      ...field('Təhvil tarixi', deadline), ...field('Paylaşım tarixi', publish),
      bigButton('Sifariş əlavə et', guard(async () => {
        await api('orders', {method: 'POST', json: {title: name.value, client: client.value || null, price: price.value,
          deadline: deadline.value, publish: publish.value}});
        show('orders');
      })),
      ...items.map(o => {
        const status = h('select', {}, statuses.map(([v, label]) => option(v, label, o.status)));
        status.onchange = () => change(o, {status: status.value});
        return h('div', {class: 'card'}, h('strong', {}, o.title),
          h('div', {class: 'muted'}, [names[o.client], `${o.price} AZN`, o.deadline && `${t('Təhvil')}: ${o.deadline}`,
            o.publish && `${t('Paylaşım')}: ${o.publish}`].filter(Boolean).join(' · ')),
          h('div', {class: 'row'}, h('div', {class: 'grow'}, status),
            h('button', {onclick: () => change(o, {paid: !o.paid})}, t(o.paid ? 'Ödənilib ✓' : 'Ödənilməyib')),
            h('button', {onclick: guard(async () => { if (confirm(t('Silinsin?'))) { await api('orders/' + o.id, {method: 'DELETE'}); show('orders'); } })}, t('Sil'))));
      }));
  },

  async clients() {
    const items = await api('clients');
    const name = h('input'), aliases = h('input', {placeholder: 'Араз маркет, Araz supermarket'});
    const logo = h('input', {type: 'file', accept: 'image/*'});
    view.replaceChildren(title('Müştərilər'), ...field('Ad', name), ...field('Digər deyiliş formaları (vergüllə)', aliases),
      ...field('Loqo', logo), bigButton('Müştəri əlavə et', guard(async () => {
        const id = logo.files[0] ? await uploadAsset(logo.files[0]) : null;
        await api('clients', {method: 'POST', json: {name: name.value, aliases: list(aliases.value), logo: id}});
        show('clients');
      })),
      ...items.map(c => h('div', {class: 'card row'},
        c.logo ? h('img', {class: 'thumb', src: '/api/assets/' + c.logo, alt: ''}) : '',
        h('div', {class: 'grow'}, c.name, h('div', {class: 'muted'}, c.aliases.join(', '))),
        h('button', {onclick: guard(async () => { if (confirm(t('Silinsin?'))) { await api('clients/' + c.id, {method: 'DELETE'}); show('clients'); } })}, t('Sil')))));
  },

  async triggers() {
    const items = await api('triggers');
    const phrases = h('input', {placeholder: 'bank kartları, банковские карты'});
    const image = h('input', {type: 'file', accept: 'image/*'});
    view.replaceChildren(title('Açar sözlər'),
      h('p', {class: 'muted'}, t('Bu söz deyiləndə şəkil bütün videolarda avtomatik çıxır.')),
      ...field('Sözlər (vergüllə)', phrases), ...field('Şəkil (məsələn, bank kartları)', image),
      bigButton('Əlavə et', guard(async () => {
        if (!image.files[0]) return toast(t('Şəkil seçin'));
        await api('triggers', {method: 'POST', json: {phrases: list(phrases.value), asset: await uploadAsset(image.files[0])}});
        show('triggers');
      })),
      ...items.map(tr => h('div', {class: 'card row'},
        h('img', {class: 'thumb', src: '/api/assets/' + tr.asset, alt: ''}),
        h('div', {class: 'grow'}, tr.phrases.join(', ')),
        h('button', {onclick: guard(async () => { if (confirm(t('Silinsin?'))) { await api('triggers/' + tr.id, {method: 'DELETE'}); show('triggers'); } })}, t('Sil')))));
  },
};

function show(tab) {
  clearTimeout(timer); current = null;
  document.querySelectorAll('nav button').forEach(b => b.classList.toggle('on', b.dataset.tab === tab));
  guard(tabs[tab])();
}

const openProject = guard(async id => {
  clearTimeout(timer); current = id;
  const p = await api('projects/' + id);
  if (current !== id) return;
  if (p.status === 'preparing' || p.status === 'rendering') {
    view.replaceChildren(h('h1', {}, p.title), h('p', {}, t(p.status === 'preparing'
      ? 'Video hazırlanır və danışıq mətnə çevrilir...' : 'Hazır video render olunur...')),
      h('progress'), h('p', {class: 'muted'}, t('Telefonu bağlaya bilərsiniz, iş serverdə davam edir.')));
    timer = setTimeout(() => openProject(id), 3000);
    return;
  }
  editor(p);
});

// hazır videonu telefona avtomatik endir (hər render üçün bir dəfə; iOS buna icazə vermir)
function autoSave(p) {
  const key = 'saved-' + p.id;
  const isIOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  if (localStorage[key] || isIOS) return;
  localStorage[key] = 1;
  h('a', {href: `/api/projects/${p.id}/out.mp4?download=true`, download: `reklam-${p.id}.mp4`}).click();
  toast(t('Video telefona yüklənir (Downloads qovluğu)'));
}

function saveBlock(p) {
  const url = `/api/projects/${p.id}/out.mp4`;
  let file;  // iOS: share pəncərəsi yalnız toxunuşla açılır, ona görə fayl əvvəlcədən yüklənir
  const btn = bigButton('Telefona saxla / paylaş', guard(async () => {
    if (file && navigator.canShare?.({files: [file]})) await navigator.share({files: [file]}).catch(() => {});
    else h('a', {href: url + '?download=true', download: ''}).click();
  }));
  fetch(url).then(r => r.blob()).then(b => file = new File([b], `reklam-${p.id}.mp4`, {type: 'video/mp4'}));
  return h('div', {}, h('h2', {}, t('Hazır video')),
    h('video', {src: url + '?v=' + Date.now(), controls: true, playsinline: true, style: 'width:100%;max-height:60vh'}), btn,
    h('p', {class: 'muted'}, t('iPhone-da: düyməyə toxunun və "Save Video" seçin.')));
}

function editor(p) {
  const portrait = p.format === '9:16';
  const video = h('video', {src: `/api/projects/${p.id}/current.mp4?v=${Date.now()}`, controls: true, playsinline: true, preload: 'auto'});
  const stage = h('div', {class: 'stage' + (portrait ? '' : ' land'),
    style: portrait ? 'aspect-ratio:9/16;width:min(100%,34vh)' : 'aspect-ratio:16/9;width:100%'}, video);
  const layer = h('div');
  stage.append(layer);
  const save = guard(async patch => {
    const at = video.currentTime;
    Object.assign(p, await api('projects/' + p.id, {method: 'PUT', json: patch}));
    editor(p);
    view.querySelector('.stage video').currentTime = at;
  });

  // söz düzəlişi: vaxt dəyişmir, yalnız yazı dəyişir
  let selected = null;
  const picked = h('p', {class: 'muted'}, t('Sözə toxunun: video həmin ana keçir.'));
  const wordInput = h('input', {autocapitalize: 'off'});
  const wordBox = h('div', {class: 'row', style: 'display:none'}, h('div', {class: 'grow'}, wordInput),
    h('button', {onclick: () => {
      const value = wordInput.value.trim();
      if (selected === null || !value) return;
      save({words: p.words.map((w, i) => i === selected ? {...w, w: value} : w)});
    }}, t('Düzəlt')));
  const words = p.words.map((w, i) => h('button', {onclick: () => {
    selected = i; video.currentTime = w.s; wordInput.value = w.w; wordBox.style.display = 'flex';
    picked.textContent = `${t('Seçilmiş söz')}: "${w.w}" (${w.s.toFixed(2)} s)`;
  }}, w.w));

  let shown = '';
  video.ontimeupdate = () => {
    const now = video.currentTime;
    const active = p.overlays.filter(o => now >= o.start && now < o.end);
    const key = active.map(o => o.id + o.start).join();
    if (key !== shown) {
      shown = key;
      layer.replaceChildren(...active.map(o => h('img', {class: 'ov ' + o.position, src: '/api/assets/' + o.asset, alt: ''})));
    }
    p.words.forEach((w, i) => words[i].classList.toggle('now', now >= w.s && now < w.e));
  };

  const image = h('input', {type: 'file', accept: 'image/*'});
  const where = h('select', {}, option('auto', 'Avtomatik (sağ / sol)'), option('left', 'Sol'), option('right', 'Sağ'),
    option('top', 'Yuxarı'), option('bottom', 'Aşağı'));
  const add = guard(async time => {
    if (!image.files[0]) return toast(t('Əvvəlcə şəkil seçin'));
    if (time === null) return toast(t('Əvvəlcə sözə toxunun'));
    const asset = await uploadAsset(image.files[0]);
    const item = {id: Math.random().toString(16).slice(2, 10), asset, time: Math.round(time * 100) / 100,
      position: where.value, duration: 3, kind: 'image'};
    await save({items: [...p.items, item]});
  });

  const edit = (o, change) => p.items.some(i => i.id === o.id)
    ? save({items: p.items.map(i => i.id === o.id ? {...i, ...change} : i).filter(i => !i.off)})
    : save({overrides: {...p.overrides, [o.id]: {...p.overrides[o.id], ...change}}});
  const nudge = (o, d) => {
    const item = p.items.find(i => i.id === o.id);
    return item ? edit(o, {time: Math.max(0, Math.round((item.time + d) * 100) / 100)})
      : edit(o, {offset: Math.round(((p.overrides[o.id]?.offset || 0) + d) * 100) / 100});
  };
  const seen = new Set();
  const overlayRows = p.overlays.map(o => {
    const first = !seen.has(o.id); seen.add(o.id);
    return h('div', {class: 'card'}, h('div', {class: 'row'},
      h('img', {class: 'thumb', src: '/api/assets/' + o.asset, alt: ''}),
      h('button', {class: 'grow', onclick: () => video.currentTime = o.start + 0.25}, `${o.start.toFixed(2)} - ${o.end.toFixed(2)} s`)),
      first ? h('div', {class: 'row'},
        h('button', {class: 'grow', onclick: () => nudge(o, -0.2)}, t('0.2 s tez')),
        h('button', {class: 'grow', onclick: () => nudge(o, 0.2)}, t('0.2 s gec')),
        h('button', {onclick: () => edit(o, {duration: (o.duration || 3) + 1})}, '+1 s'),
        h('button', {onclick: () => edit(o, {duration: Math.max(1, (o.duration || 3) - 1)})}, '-1 s'),
        h('button', {onclick: () => edit(o, {off: true})}, t('Sil'))) : '');
  });

  const text = h('textarea', {rows: 4}, p.words.map(w => w.w).join(' '));
  const style = h('select', {}, option('klassik', 'Klassik ağ', p.style), option('sari', 'Sarı', p.style), option('qutu', 'Rəngli qutu', p.style));
  const captions = h('select', {}, option('1', 'Subtitr olsun', p.captions ? '1' : '0'), option('0', 'Subtitrsiz', p.captions ? '1' : '0'));
  const outro = h('textarea', {rows: 3, placeholder: t('Sonda görünəcək ünvan, telefon, Instagram')}, p.outro);
  // səs əvəzi və fon musiqisi
  const sendAudio = (kind, input) => guard(async () => {
    if (!input.files[0]) return toast(t('Əvvəlcə audio seçin'));
    await api('projects/' + p.id, {method: 'PUT', json: settings()});
    const fd = new FormData(); fd.append('file', input.files[0]);
    await api(`projects/${p.id}/${kind}`, {method: 'POST', body: fd});
    openProject(p.id);
  });
  const dropAudio = kind => guard(async () => { await api(`projects/${p.id}/${kind}`, {method: 'DELETE'}); openProject(p.id); });
  const voice = h('input', {type: 'file', accept: '.mp3,audio/*'});
  const music = h('input', {type: 'file', accept: '.mp3,audio/*'});
  const volume = h('input', {type: 'range', min: 0, max: 100, step: 5, value: p.music_volume ?? 20});
  const volumeText = h('p', {class: 'muted'});
  const player = p.has_music ? h('audio', {src: `/api/projects/${p.id}/music?v=${Date.now()}`, loop: true, preload: 'auto'}) : null;
  const applyVolume = () => {
    volumeText.textContent = `${t('Musiqinin səsi')}: ${volume.value}%`;
    if (player) player.volume = volume.value / 100;
  };
  volume.oninput = applyVolume;
  volume.onchange = guard(async () => { await api('projects/' + p.id, {method: 'PUT', json: {music_volume: +volume.value}}); p.music_volume = +volume.value; });
  applyVolume();
  if (player) {  // önizləmədə musiqi video ilə birlikdə çalır
    const sync = () => { if (player.duration) player.currentTime = video.currentTime % player.duration; };
    video.onplay = () => { sync(); player.play().catch(() => {}); };
    video.onpause = video.onended = () => player.pause();
    video.onseeked = sync;
  }

  const settings = () => {
    const fixed = text.value.trim().split(/\s+/).filter(Boolean);
    const body = {music_volume: +volume.value, style: style.value, captions: captions.value === '1', outro: outro.value};
    if (fixed.join(' ') !== p.words.map(w => w.w).join(' ')) {
      // söz sayı eynidirsə vaxtlar dəqiq qalır; fərqlidirsə eyni aralıqda bölünür
      const from = p.words[0]?.s ?? 0, to = p.words.at(-1)?.e ?? p.duration, step = (to - from) / fixed.length;
      body.words = fixed.map((w, i) => fixed.length === p.words.length ? {...p.words[i], w}
        : {w, s: +(from + i * step).toFixed(2), e: +(from + (i + 1) * step).toFixed(2)});
    }
    return body;
  };

  view.replaceChildren(...[h('h1', {}, p.title),
    p.error ? h('p', {class: 'warn'}, t('Xəta') + ': ' + p.error) : null,
    p.status === 'done' ? saveBlock(p) : null,
    h('h2', {}, t('Önizləmə')), stage,
    h('h2', {}, t('Danışıq')), h('div', {class: 'words'}, words), picked, wordBox,
    h('h2', {}, t('Şəkil əlavə et')), ...field('Şəkil', image), ...field('Yeri', where),
    h('div', {class: 'row'},
      h('button', {class: 'grow', onclick: () => add(selected === null ? null : p.words[selected].s)}, t('Seçilmiş sözdə')),
      h('button', {class: 'grow', onclick: () => add(video.currentTime)}, t('Videonun bu anında'))),
    h('h2', {}, `${t('Şəkillər')} (${p.overlays.length})`), ...overlayRows,
    p.missing.length ? h('p', {class: 'warn'}, t('Bəzi açar sözlər danışıqda tapılmadı. Mətni düzəldin və ya şəkli sözə toxunaraq əlavə edin.')) : null,
    h('h2', {}, t('Subtitr mətni')), text,
    ...field('Üslub', style), ...field('Subtitr', captions), ...field('Son yazı', outro),
    h('h2', {}, t('Səs')), ...field('Öz səs yazınız (MP3): orijinal səsi əvəz edir', voice),
    h('button', {class: 'main', onclick: sendAudio('voice', voice)}, t('Səsi əvəz et')),
    p.has_voice ? bigButton('Orijinal səsə qayıt', dropAudio('voice')) : null,
    h('h2', {}, t('Fon musiqisi')), ...field('Musiqi faylı (MP3)', music),
    h('button', {class: 'main', onclick: sendAudio('music', music)}, t('Musiqi əlavə et')),
    player, volumeText, volume,
    h('p', {class: 'muted'}, t('Danışıq gedəndə musiqi avtomatik alçalır.')),
    p.has_music ? bigButton('Musiqini sil', dropAudio('music')) : null,
    bigButton('Dəyişiklikləri saxla', () => save(settings())),
    bigButton('Hazır videonu yarat', guard(async () => {
      await api('projects/' + p.id, {method: 'PUT', json: settings()});
      await api(`projects/${p.id}/render`, {method: 'POST'});
      localStorage.removeItem('saved-' + p.id);
      openProject(p.id);
    }))].filter(Boolean));
  if (p.status === 'done') autoSave(p);
}

// telefonun ekranına quraşdırma
let installEvent;
addEventListener('beforeinstallprompt', e => { e.preventDefault(); installEvent = e; });
const installButton = document.getElementById('install');
if (matchMedia('(display-mode: standalone)').matches || navigator.standalone) installButton.hidden = true;
installButton.textContent = t('Quraşdır');
installButton.onclick = async () => {
  if (installEvent) { installEvent.prompt(); await installEvent.userChoice; installEvent = null; return; }
  alert(t('iPhone: Safari-də "Share" düyməsi, sonra "Add to Home Screen". Android: brauzer menyusu, sonra "Add to Home screen".'));
};

document.documentElement.lang = LANG;
const langButton = document.getElementById('lang');
langButton.textContent = LANG === 'ru' ? 'Azərbaycanca' : 'Русский';
langButton.onclick = () => { localStorage.lang = LANG === 'ru' ? 'az' : 'ru'; location.reload(); };
document.querySelectorAll('nav button').forEach(b => { b.textContent = t(b.textContent); b.onclick = () => show(b.dataset.tab); });
show('new');
