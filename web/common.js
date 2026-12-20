const TG = window.Telegram && Telegram.WebApp;
const APP_KIND = document.documentElement.dataset.app;
const DEV = new URLSearchParams(location.search).get('dev');
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = n => Number(n || 0).toLocaleString('ru-RU').replace(/\u00a0/g, ' ') + " so'm";
const fdt = s => s ? new Date(s).toLocaleString('uz-UZ', { timeZone: 'Asia/Tashkent', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }) : '';
const initials = n => (String(n || '?').trim().split(/\s+/).slice(0, 2).map(x => x[0] || '').join('') || '?').toUpperCase();
const store = {
  get(k, d = null) { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (e) { } },
  del(k) { try { localStorage.removeItem(k); } catch (e) { } },
};
if (TG) { try { TG.ready(); TG.expand(); } catch (e) { } }

/* ---------- mavzu: avto (Telegram) / yorug' / qorong'u ---------- */
const THEME_KEY = 'gg_theme';
const THEME_BG = { light: '#ffffff', dark: '#000000' };
const themeMode = () => store.get(THEME_KEY, 'auto');
function effectiveTheme() {
  const m = themeMode();
  if (m === 'light' || m === 'dark') return m;
  if (TG && TG.colorScheme) return TG.colorScheme;
  return matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}
function applyTheme() {
  const th = effectiveTheme();
  document.documentElement.dataset.theme = th;
  const meta = document.querySelector('meta[name=theme-color]');
  if (meta) meta.setAttribute('content', THEME_BG[th]);
  if (TG) {
    try { TG.setHeaderColor(THEME_BG[th]); } catch (e) { }
    try { TG.setBackgroundColor(THEME_BG[th]); } catch (e) { }
    try { TG.setBottomBarColor(THEME_BG[th]); } catch (e) { }
  }
}
function setTheme(m) { store.set(THEME_KEY, m); applyTheme(); }
applyTheme();
if (TG) TG.onEvent('themeChanged', applyTheme);
try { matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme); } catch (e) { }

/* ---------- ikonalar: o'zimiz chizgan to'plam (chiziq + yumshoq to'ldirish) ---------- */
// qiymat: 'chiziq' yoki ['chiziq', 'yopiq shakl to'ldirish uchun']
const P = {
  home: ['M4 10.6 12 4l8 6.6V19a1.5 1.5 0 0 1-1.5 1.5H15V15H9v5.5H5.5A1.5 1.5 0 0 1 4 19z', 'M4 10.6 12 4l8 6.6V19a1.5 1.5 0 0 1-1.5 1.5H15V15H9v5.5H5.5A1.5 1.5 0 0 1 4 19z'],
  bag: ['M9 8V7a3 3 0 0 1 6 0v1M5.4 8h13.2l-1 11.3a1.6 1.6 0 0 1-1.6 1.4H8a1.6 1.6 0 0 1-1.6-1.4z', 'M5.4 8h13.2l-1 11.3a1.6 1.6 0 0 1-1.6 1.4H8a1.6 1.6 0 0 1-1.6-1.4z'],
  list: ['M6.5 3.5h11a1 1 0 0 1 1 1v16l-2.4-1.6-2.1 1.6-2-1.6-2 1.6-2.1-1.6-2.4 1.6v-16a1 1 0 0 1 1-1zM9.5 8.5h5M9.5 12.2h5', 'M6.5 3.5h11a1 1 0 0 1 1 1v16l-2.4-1.6-2.1 1.6-2-1.6-2 1.6-2.1-1.6-2.4 1.6v-16a1 1 0 0 1 1-1z'],
  user: ['M12 11.6a3.8 3.8 0 1 0 0-7.6 3.8 3.8 0 0 0 0 7.6zM4.6 20.5c.6-3.6 3.5-5.6 7.4-5.6s6.8 2 7.4 5.6', 'M12 11.6a3.8 3.8 0 1 0 0-7.6 3.8 3.8 0 0 0 0 7.6z'],
  plus: 'M12 5.5v13M5.5 12h13', minus: 'M5.5 12h13', close: 'M6.5 6.5l11 11M17.5 6.5l-11 11',
  back: 'M14.5 5.5 8 12l6.5 6.5', next: 'M9.5 5.5 16 12l-6.5 6.5',
  store: ['M4 9.6 5.2 4.5h13.6L20 9.6M4 9.6a2.7 2.7 0 0 0 5.3 0 2.7 2.7 0 0 0 5.4 0 2.7 2.7 0 0 0 5.3 0M5.5 12.6v7h13v-7M10 19.6v-4h4v4', 'M5.5 12.6v7h13v-7z'],
  pin: ['M12 21s6.5-5.6 6.5-11a6.5 6.5 0 0 0-13 0c0 5.4 6.5 11 6.5 11zM12 12.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4z', 'M12 21s6.5-5.6 6.5-11a6.5 6.5 0 0 0-13 0c0 5.4 6.5 11 6.5 11z'],
  edit: 'M4.5 19.5l.8-3.7L16.7 4.4a1.8 1.8 0 0 1 2.5 0l.4.4a1.8 1.8 0 0 1 0 2.5L8.2 18.7zM14.6 6.5l2.9 2.9',
  trash: 'M5 7h14M10 4h4M7 7l.8 12a1.5 1.5 0 0 0 1.5 1.4h5.4a1.5 1.5 0 0 0 1.5-1.4L17 7M10 11v5M14 11v5',
  chart: 'M6 20v-7M12 20V5M18 20v-10',
  gear: ['M4 7.5h9M17.5 7.5H20M4 16.5h2.5M11 16.5h9M15.2 10a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM8.8 19a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z', 'M15.2 10a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM8.8 19a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z'],
  truck: ['M3 6.5h10.5V16H3zM13.5 9.5h4l3 3.2V16h-7M7 19.2a1.8 1.8 0 1 0 0-3.6 1.8 1.8 0 0 0 0 3.6zM17 19.2a1.8 1.8 0 1 0 0-3.6 1.8 1.8 0 0 0 0 3.6z', 'M3 6.5h10.5V16H3z'],
  map: ['M9 5 3.5 7v12L9 17l6 2 5.5-2V5L15 7zM9 5v12M15 7v12', 'M9 5 3.5 7v12L9 17z'],
  shield: ['M12 3.5 19 6v5.5c0 4.4-3 7.5-7 9-4-1.5-7-4.6-7-9V6zM9 12l2.2 2.2L15.2 10', 'M12 3.5 19 6v5.5c0 4.4-3 7.5-7 9-4-1.5-7-4.6-7-9V6z'],
  search: 'M10.8 17.6a6.8 6.8 0 1 0 0-13.6 6.8 6.8 0 0 0 0 13.6zM20 20l-4.4-4.4',
  box: ['M12 3.5 20 7.5v9L12 20.5 4 16.5v-9zM4 7.5l8 4 8-4M12 11.5v9', 'M12 3.5 20 7.5l-8 4-8-4z'],
  check: 'M5 12.5l4.5 4.5L19 7.5',
  star: ['M12 3.8l2.5 5.2 5.7.8-4.1 4 1 5.7L12 16.8l-5.1 2.7 1-5.7-4.1-4 5.7-.8z', 'M12 3.8l2.5 5.2 5.7.8-4.1 4 1 5.7L12 16.8l-5.1 2.7 1-5.7-4.1-4 5.7-.8z'],
  log: ['M9 4.5h6v2H9zM7 5.5h10a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1v-13a1 1 0 0 1 1-1zM9 11h6M9 15h4', 'M7 5.5h10a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1v-13a1 1 0 0 1 1-1z'],
  sun: ['M12 16.2a4.2 4.2 0 1 0 0-8.4 4.2 4.2 0 0 0 0 8.4zM12 2.8v2M12 19.2v2M2.8 12h2M19.2 12h2M5.5 5.5l1.4 1.4M17.1 17.1l1.4 1.4M5.5 18.5l1.4-1.4M17.1 6.9l1.4-1.4', 'M12 16.2a4.2 4.2 0 1 0 0-8.4 4.2 4.2 0 0 0 0 8.4z'],
  moon: ['M20 14.6A8.3 8.3 0 0 1 9.4 4a8.3 8.3 0 1 0 10.6 10.6z', 'M20 14.6A8.3 8.3 0 0 1 9.4 4a8.3 8.3 0 1 0 10.6 10.6z'],
  auto: ['M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17zM12 3.5v17', 'M12 3.5a8.5 8.5 0 0 1 0 17z'],
  globe: 'M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17zM3.5 12h17M12 3.5c2.4 2.4 3.6 5.2 3.6 8.5s-1.2 6.1-3.6 8.5c-2.4-2.4-3.6-5.2-3.6-8.5S9.6 5.9 12 3.5z',
  phone: ['M7 3.5h3l1.5 4-2 1.3a11 11 0 0 0 5.7 5.7l1.3-2 4 1.5v3a2 2 0 0 1-2.2 2A15.5 15.5 0 0 1 5 5.7 2 2 0 0 1 7 3.5z', 'M7 3.5h3l1.5 4-2 1.3a11 11 0 0 0 5.7 5.7l1.3-2 4 1.5v3a2 2 0 0 1-2.2 2A15.5 15.5 0 0 1 5 5.7 2 2 0 0 1 7 3.5z'],
  heart: ['M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.3a4.3 4.3 0 0 1 7.5 2.5C19.5 15.4 12 20 12 20z', 'M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.3a4.3 4.3 0 0 1 7.5 2.5C19.5 15.4 12 20 12 20z'],
  camera: ['M4 8.5h3L8.5 6h7L17 8.5h3v10H4zM12 16.2a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M4 8.5h3L8.5 6h7L17 8.5h3v10H4z'],
  clock: ['M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17zM12 7.6V12l3 2', 'M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17z'],
  bell: ['M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 1.5h-15zM10 20.5a2 2 0 0 0 4 0', 'M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 1.5h-15z'],
  grid: ['M4.5 4.5h6v6h-6zM13.5 4.5h6v6h-6zM4.5 13.5h6v6h-6zM13.5 13.5h6v6h-6z', 'M4.5 4.5h6v6h-6zM13.5 13.5h6v6h-6z'],
  utensils: 'M7 3.5v7M4.5 3.5v5a2.5 2.5 0 0 0 5 0v-5M7 10.5v10M16.5 20.5v-17c-2.2.9-3.5 3.3-3.5 6.5v2.5h3.5',
  basket: ['M3.5 5h2.2l2 10.2h9.6l1.9-7.4H6.5M9.5 19.6a1 1 0 1 0 0-.01M16.5 19.6a1 1 0 1 0 0-.01', 'M6.5 7.8h12.2l-1.4 7.4H7.7z'],
  cross: ['M9 4.5h6V9h4.5v6H15v4.5H9V15H4.5V9H9z', 'M9 4.5h6V9h4.5v6H15v4.5H9V15H4.5V9H9z'],
  wallet: ['M4.5 7.5h14a1.5 1.5 0 0 1 1.5 1.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18V8.5a2 2 0 0 1 2-2h10M16 13.4h.01', 'M4.5 7.5h14a1.5 1.5 0 0 1 1.5 1.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18V8.5a2 2 0 0 1 2-2z'],
  chat: ['M5 5h14a1.5 1.5 0 0 1 1.5 1.5v9A1.5 1.5 0 0 1 19 17h-7l-4.5 3.5V17H5a1.5 1.5 0 0 1-1.5-1.5v-9A1.5 1.5 0 0 1 5 5zM8.5 11h.01M12 11h.01M15.5 11h.01', 'M5 5h14a1.5 1.5 0 0 1 1.5 1.5v9A1.5 1.5 0 0 1 19 17h-7l-4.5 3.5V17H5a1.5 1.5 0 0 1-1.5-1.5v-9A1.5 1.5 0 0 1 5 5z'],
  cash: ['M3.5 7h17v10h-17zM12 14.8a2.8 2.8 0 1 0 0-5.6 2.8 2.8 0 0 0 0 5.6zM6.5 12h.01M17.5 12h.01', 'M3.5 7h17v10h-17z'],
  copy: ['M9 9h10.5v10.5H9zM15 9V4.5H4.5V15H9', ''],
  refresh: 'M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 4.5v4.2h-4.2',
};
const ic = n => {
  const v = P[n] || P.box, d = Array.isArray(v) ? v[0] : v, f = Array.isArray(v) ? v[1] : '';
  return `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${f ? `<path class="f" d="${f}"/>` : ''}<path d="${d}"/></svg>`;
};

/* ---------- o'zim chizgan illyustratsiyalar (emoji o'rniga) ---------- */
const _o = (d, op) => `<path d="${d}" fill="currentColor" opacity="${op}"/>`;
const _s = d => `<path d="${d}" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`;
const _shadow = '<ellipse cx="60" cy="106" rx="32" ry="5" fill="currentColor" opacity=".12"/>';
const ART = {
  dish: _shadow + '<circle cx="60" cy="70" r="32" fill="currentColor" opacity=".13"/><circle cx="60" cy="70" r="32" fill="none" stroke="currentColor" stroke-width="3"/><circle cx="60" cy="70" r="20" fill="currentColor" opacity=".2"/>' + _s('M48 34c-4-5 4-8 0-14M60 32c-4-5 4-8 0-14M72 34c-4-5 4-8 0-14') + '<circle cx="54" cy="66" r="4" fill="currentColor" opacity=".55"/><circle cx="67" cy="74" r="3" fill="currentColor" opacity=".55"/>',
  basket: _shadow + _o('M26 50h68l-7 46a8 8 0 0 1-8 7H41a8 8 0 0 1-8-7z', .16) + _s('M26 50h68l-7 46a8 8 0 0 1-8 7H41a8 8 0 0 1-8-7z') + _s('M44 50V40a16 16 0 0 1 32 0v10') + _s('M48 72c4 8 20 8 24 0'),
  pill: _shadow + '<g transform="rotate(-40 60 58)"><rect x="18" y="38" width="84" height="40" rx="20" fill="currentColor" opacity=".13"/><path d="M60 38h22a20 20 0 0 1 0 40H60z" fill="currentColor" opacity=".32"/><rect x="18" y="38" width="84" height="40" rx="20" fill="none" stroke="currentColor" stroke-width="3"/><path d="M60 38v40" stroke="currentColor" stroke-width="3"/></g>',
  store: _shadow + _o('M26 58h68v44H26z', .13) + _s('M26 58v44h68V58') + _o('M20 58l6-26h68l6 26c0 6-5 10-10 10s-10-4-10-10c0 6-5 10-10 10s-10-4-10-10c0 6-5 10-10 10s-10-4-10-10c0 6-5 10-10 10S20 64 20 58z', .3) + _s('M20 58l6-26h68l6 26c0 6-5 10-10 10s-10-4-10-10c0 6-5 10-10 10s-10-4-10-10c0 6-5 10-10 10s-10-4-10-10c0 6-5 10-10 10S20 64 20 58z') + _s('M50 80h20v22H50z'),
  box: _shadow + _o('M60 24l34 17v38L60 96 26 79V41z', .14) + _s('M60 24l34 17v38L60 96 26 79V41zM26 41l34 17 34-17M60 58v38'),
  scooter: '<circle cx="30" cy="92" r="12" fill="none" stroke="currentColor" stroke-width="4"/><circle cx="96" cy="92" r="12" fill="none" stroke="currentColor" stroke-width="4"/>' + '<path d="M30 92h18c8 0 10-6 14-12h22M96 92 86 50M78 50h16" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>' + '<rect x="8" y="46" width="44" height="32" rx="7" fill="currentColor" opacity=".3"/><rect x="8" y="46" width="44" height="32" rx="7" fill="none" stroke="currentColor" stroke-width="3.5"/><path d="M18 58h24" stroke="currentColor" stroke-width="3.5" stroke-linecap="round"/><path d="M52 78h12" stroke="currentColor" stroke-width="4" stroke-linecap="round"/>',
};
const art = (k = 'box', cls = '') => `<svg class="art ${cls}" viewBox="0 0 120 120" aria-hidden="true">${ART[k] || ART.box}</svg>`;
const KART = { restaurant: 'dish', market: 'basket', pharmacy: 'pill', shop: 'store' };
const phHtml = (kind, cls = '') => `<div class="ph ${cls}">${art(KART[kind] || 'dish')}</div>`;
function phFix(el, kind) { el.outerHTML = phHtml(kind); }

/* ---------- Kirish (hamkor / kuryer: login va parol, qurilmada eslab qolinadi) ---------- */
const NEEDS_LOGIN = APP_KIND === 'partner' || APP_KIND === 'courier';
const TOKEN_KEY = 'gg_token_' + APP_KIND;
function getToken() { if (!NEEDS_LOGIN) return ''; try { return localStorage.getItem(TOKEN_KEY) || ''; } catch (e) { return ''; } }
function setToken(t) { try { t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY); } catch (e) { } }
async function logout() {
  try { await api('/logout', { method: 'POST' }); } catch (e) { }
  setToken(''); location.reload();
}
function loginScreen(title, onOk) {
  const nv = $('#nav'); if (nv) nv.innerHTML = '';
  $('#app').innerHTML = `<form class="lg" id="lg" autocomplete="on"><img class="lg-logo" src="/static/logo.png?v=1" alt="G'ijduvon Go"><h1>${esc(title)}</h1><p class="sub">Administrator bergan login va parolni kiriting. Qurilmada eslab qolinadi, har safar so'ralmaydi.</p>
   <label class="f"><span>Login</span><input class="inp" name="username" id="lg-u" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false" required></label>
   <label class="f"><span>Parol</span><div class="lg-pw"><input class="inp" name="password" id="lg-p" type="password" autocomplete="current-password" required><button type="button" class="ibtn" id="lg-eye" aria-label="Ko'rsatish">${ic('search')}</button></div></label>
   <button class="btn block" id="lg-go" type="submit">Kirish</button></form>`;
  $('#lg-eye').onclick = () => { const p = $('#lg-p'); p.type = p.type === 'password' ? 'text' : 'password'; };
  $('#lg').onsubmit = async e => {
    e.preventDefault();
    const btn = $('#lg-go'); btn.disabled = true;
    try {
      const r = await api('/login', { method: 'POST', body: { role: APP_KIND, login: $('#lg-u').value, password: $('#lg-p').value } });
      setToken(r.token); haptic(); onOk();
    } catch (er) { toast(errMsg(er), 'err'); btn.disabled = false; }
  };
}

/* ---------- API ---------- */
const ERR = {
  auth_failed: "Sessiya tugagan. Ilovani Telegram orqali qayta oching", network: "Internet aloqasi yo'q", not_partner: "Siz hamkor sifatida ulanmagansiz",
  not_courier: "Siz kuryer sifatida ulanmagansiz", not_admin: "Ruxsat yo'q", partner_closed: "Hamkor hozir yopiq", partner_not_found: "Hamkor topilmadi",
  min_order: "Minimal buyurtma summasiga yetmadi", product_unavailable: "Ba'zi mahsulotlar mavjud emas", product_not_found: "Mahsulot topilmadi", zone_invalid: "Hudud noto'g'ri",
  bad_transition: "Bu amalni hozir bajarib bo'lmaydi", order_not_found: "Buyurtma topilmadi", duplicate: "Bunday yozuv allaqachon bor",
  bad_product: "Nom va narxni to'g'ri kiriting", bad_price: "Narxni raqamlarda kiriting", bad_name: "Nomni kiriting", courier_invalid: "Kuryer noto'g'ri", cannot_review: "Baholab bo'lmaydi",
  bad_image: "Rasm juda katta yoki noto'g'ri. Boshqa rasm tanlang", bad_image_open: "Rasm ochilmadi. JPG yoki PNG formatdagi rasm tanlang (HEIC qo'llab-quvvatlanmaydi)", location_incomplete: "Joylashuv koordinatalari to'liq emas",
  bad_profile: "Ism va telefonni to'g'ri kiriting", orders_paused: "Hozircha buyurtmalar qabul qilinmayapti. Birozdan so'ng urinib ko'ring",
  blocked: "Hisobingiz bloklangan. Administratorga murojaat qiling", in_use: "Buyurtmalarda ishlatilgan, o'chirib bo'lmaydi. Faolsizlantiring",
  customer_not_found: "Mijoz topilmadi", bad_hours: "Ish vaqtini SS:DD ko'rinishida kiriting (masalan 09:00)",
  admin_only: "Buni faqat administrator o'zgartira oladi", bad_login: "Login yoki parol noto'g'ri",
  location_required: "Yetkazish narxi uchun joylashuvni (GPS) aniqlang", too_many_orders: "Juda ko'p buyurtma. Birozdan so'ng urinib ko'ring", too_many_requests: "Juda tez-tez so'rov. Birozdan so'ng urinib ko'ring", conflict: "Qayta urinib ko'ring", payload_too_large: "Fayl juda katta", bad_kind: "Tur noto'g'ri", too_many_attempts: "Juda ko'p urinish. 10 daqiqadan so'ng qayta urinib ko'ring", bad_login_format: "Login 3-30 ta belgi: lotin harflari, raqam, nuqta, tag chiziq",
  bad_password: "Parol 8 dan 64 tagacha belgidan iborat bo'lsin",
  card_unavailable: "Karta bilan to'lov hozir mavjud emas. Naqd to'lovni tanlang", payment_pending: "Avval oldingi to'lovni yakunlang yoki Buyurtmalar bo'limida bekor qiling",
  phone_required: "Telefon raqamingiz tasdiqlanmagan. Botga qaytib /start bosing", payment_unavailable: "To'lovni ochib bo'lmadi. Birozdan so'ng qayta urinib ko'ring yoki naqd to'lovni tanlang",
};
const errMsg = e => ERR[e.message] || (/^bad_/.test(e.message) ? "Maydonlarni tekshiring" : "Xatolik. Qayta urinib ko'ring");
async function api(path, o = {}) {
  const headers = { 'Content-Type': 'application/json', 'X-Init-Data': (TG && TG.initData) || '', ...(o.headers || {}) };
  if (DEV) headers['X-Dev-User'] = DEV;
  const tk = getToken(); if (tk) headers.Authorization = 'Bearer ' + tk;
  let r;
  try { r = await fetch('/api/v1' + path, { method: o.method || 'GET', headers, body: o.body ? JSON.stringify(o.body) : undefined }); }
  catch (e) { throw new Error('network'); }
  if (!r.ok) {
    if (r.status === 401 && tk && NEEDS_LOGIN && path !== '/login' && path !== '/logout') { setToken(''); location.reload(); }  // sessiya tugagan: qayta kirish oynasi
    let m = r.status === 401 ? 'auth_failed' : 'error';
    try { const j = await r.json(); if (typeof j.detail === 'string') m = j.detail; else if (r.status === 422) m = 'bad_request'; } catch { }
    if (r.status === 403 && m === 'phone_required') showPhoneGate();
    throw new Error(m);
  }
  return r.json();
}
function showPhoneGate() {
  if (document.getElementById('phone-gate')) return;
  const ru = (TG && TG.initDataUnsafe && TG.initDataUnsafe.user && TG.initDataUnsafe.user.language_code) === 'ru';
  const d = document.createElement('div'); d.id = 'phone-gate';
  d.style.cssText = 'position:fixed;inset:0;z-index:9999;background:var(--bg);color:var(--text);display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:32px;gap:14px';
  d.innerHTML = `<div style="font-size:44px">📱</div><h2 style="margin:0">${ru ? 'Подтвердите номер телефона' : 'Telefon raqamini tasdiqlang'}</h2>
    <p style="margin:0;color:var(--mute);max-width:320px;line-height:1.5">${ru ? 'Вернитесь в бота, отправьте /start и нажмите кнопку «Raqamni tasdiqlash». После этого откройте приложение снова.' : 'Botga qaytib /start yuboring va «Raqamni tasdiqlash» tugmasini bosing. Shundan keyin ilovani qayta oching.'}</p>
    <button class="btn" id="pg-close" style="margin-top:8px">${ru ? 'Вернуться в бота' : 'Botga qaytish'}</button>`;
  document.body.appendChild(d);
  d.querySelector('#pg-close').onclick = () => { try { TG.close(); } catch (e) { location.reload(); } };
}

/* ---------- UI yordamchilari ---------- */
function toast(m, type) {
  document.querySelectorAll('.toast').forEach(x => x.remove());
  const t = document.createElement('div'); t.className = 'toast ' + (type || '');
  t.innerHTML = (type === 'ok' ? ic('check') : type === 'err' ? ic('close') : '') + `<span>${esc(m)}</span>`;
  document.body.appendChild(t); setTimeout(() => t.remove(), 2600);
}
function haptic(k = 'success') { try { TG && TG.HapticFeedback.notificationOccurred(k); } catch (e) { } }
function tap() { try { TG && TG.HapticFeedback.impactOccurred('light'); } catch (e) { } }
function ask(msg) { return new Promise(r => { try { TG && TG.showConfirm ? TG.showConfirm(msg, r) : r(confirm(msg)); } catch (e) { r(confirm(msg)); } }); }
const empty = (m, i = 'box', extra = '') => `<div class="empty">${ic(i)}<div>${esc(m)}</div>${extra}</div>`;
const skel = (n = 3, type = 'row') => {
  const one = {
    row: '<div class="skel"></div>',
    card: '<div class="sk-card"><div class="sk sk-img"></div><div class="sk-body"><div class="sk sk-l w60"></div><div class="sk sk-l w40"></div></div></div>',
    ord: '<div class="sk-ord"><div class="sk-top"><div class="sk sk-l w40"></div><div class="sk sk-pill"></div></div><div class="sk sk-l w70"></div><div class="sk sk-l w30"></div></div>',
    cart: '<div class="sk-cart"><div class="sk sk-th"></div><div class="grow"><div class="sk sk-l w60"></div><div class="sk sk-l w30"></div></div><div class="sk sk-pill"></div></div>',
    co: '<div class="sk-co"><div class="sk sk-dot"></div><div class="grow"><div class="sk sk-l w30"></div><div class="sk sk-l w70"></div></div></div>',
    prod: '<div class="sk-prod"><div class="sk sk-sq"></div><div class="sk sk-l w70"></div><div class="sk sk-l w40"></div></div>',
  }[type] || '<div class="skel"></div>';
  if (type === 'page') return '<div class="sk sk-hero"></div><div class="sk-pg"><div class="sk sk-l sk-h w60"></div><div class="sk sk-l w40"></div><div class="sk-grid">' + Array(4).fill(skel(1, 'prod')).join('') + '</div></div>';
  return Array(n).fill(one).join('');
};
let _backFn = null;
function setBack(fn) {
  if (!TG || !TG.BackButton) return;
  try { if (_backFn) TG.BackButton.offClick(_backFn); } catch (e) { }
  _backFn = fn || null;
  try { if (fn) { TG.BackButton.onClick(fn); TG.BackButton.show(); } else TG.BackButton.hide(); } catch (e) { }
}
function sheet(html) {
  const b = document.createElement('div'); b.className = 'sheet-back';
  b.innerHTML = `<div class="sheet"><div class="grab"></div><button class="ibtn sheet-x" data-close aria-label="Yopish">${ic('close')}</button>${html}</div>`;
  const close = () => { b.remove(); document.body.classList.remove('lock'); document.removeEventListener('keydown', onKey); };
  const onKey = e => { if (e.key === 'Escape') close(); };
  b.close = close;
  b.addEventListener('click', e => { if (e.target === b || e.target.closest('[data-close]')) close(); });
  const origRemove = b.remove.bind(b);
  b.remove = () => { origRemove(); document.body.classList.remove('lock'); document.removeEventListener('keydown', onKey); };
  document.addEventListener('keydown', onKey);
  document.body.classList.add('lock');
  document.body.appendChild(b); return b;
}
function fieldHtml(f, v, vals = {}) {
  const val = v ?? f.def ?? '';
  let el;
  if (f.type === 'image') {
    const current = vals[f.previewKey || 'image_url'];
    el = `<label class="upload"><input type="file" name="${esc(f.k)}" accept="image/*" hidden><span class="image-preview" id="img-preview-${esc(f.k)}">${current ? `<img src="${esc(current)}" alt="Joriy rasm">` : `${ic('camera')}<span class="sub">Rasm tanlash · avtomatik kichraytiriladi</span>`}</span></label>`;
  }
  else if (f.type === 'textarea') el = `<textarea class="inp" name="${f.k}">${esc(val)}</textarea>`;
  else if (f.type === 'select') el = `<select class="inp" name="${f.k}">${f.options.map(([k, l]) => `<option value="${esc(k)}" ${k == val ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>`;
  else if (f.type === 'checkbox') return `<label class="row between toggle-row"><span>${esc(f.label)}</span><input type="checkbox" class="tg" name="${f.k}" ${(v ?? f.def ?? true) ? 'checked' : ''}></label>`;
  else el = `<input class="inp" name="${f.k}" type="${f.type || 'text'}" ${f.type === 'number' ? 'inputmode="numeric"' : ''} value="${esc(val)}" ${f.ph ? `placeholder="${esc(f.ph)}"` : ''}>`;
  return `<label class="f"><span>${esc(f.label)}</span>${el}</label>`;
}
/* Rasmni yuklashdan oldin brauzerda kichraytiradi (telefon rasmlari 3-12 MB bo'ladi): eng uzun tomon 1280 px, JPEG ~150-300 KB.
   EXIF yo'nalishi hisobga olinadi, shaffof PNG oq fonga qo'yiladi. */
async function prepareImage(file, max = 1280, quality = 0.86) {
  if (!file || file.size > 40 * 1024 * 1024) throw new Error('bad_image');
  let src, w, h, free = () => {};
  try {
    if (window.createImageBitmap) {
      let bmp; try { bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }); } catch (e) { bmp = await createImageBitmap(file); }
      src = bmp; w = bmp.width; h = bmp.height; free = () => bmp.close && bmp.close();
    } else throw new Error('no_bitmap');
  } catch (e) {
    const url = URL.createObjectURL(file);
    try {
      const img = new Image(); img.decoding = 'async'; img.src = url; await img.decode();
      src = img; w = img.naturalWidth; h = img.naturalHeight;
    } catch (e2) { URL.revokeObjectURL(url); throw new Error('bad_image_open'); }
    free = () => URL.revokeObjectURL(url);
  }
  try {
    if (!w || !h) throw new Error('bad_image_open');
    const s = Math.min(1, max / Math.max(w, h)), cw = Math.max(1, Math.round(w * s)), ch = Math.max(1, Math.round(h * s));
    const cv = document.createElement('canvas'); cv.width = cw; cv.height = ch;
    const g = cv.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, cw, ch); g.imageSmoothingQuality = 'high'; g.drawImage(src, 0, 0, cw, ch);
    const blob = await new Promise(res => cv.toBlob(res, 'image/jpeg', quality));
    if (!blob) throw new Error('bad_image_open');
    if (blob.size > 4.5 * 1024 * 1024) throw new Error('bad_image');
    return await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(String(r.result)); r.onerror = () => rej(new Error('bad_image')); r.readAsDataURL(blob); });
  } finally { free(); }
}
function formSheet(title, fields, vals, onSave, extra = '') {
  const b = sheet(`<h3>${esc(title)}</h3>${fields.map(f => fieldHtml(f, vals[f.k], vals)).join('')}<button class="btn block" id="fs-save">Saqlash</button>${extra}`);
  fields.filter(f => f.type === 'image').forEach(f => {
    const input = b.querySelector(`[name="${f.k}"]`);
    input?.addEventListener('change', () => {
      const file = input.files?.[0];
      if (!file) return;
      const preview = b.querySelector(`#img-preview-${f.k}`);
      input._data = null;
      if (preview) preview.classList.add('busy');
      prepareImage(file).then(data => {
        input._data = data;
        if (preview) { preview.classList.remove('busy'); preview.innerHTML = `<img src="${data}" alt="Tanlangan rasm">`; }
      }).catch(er => { input.value = ''; input._data = null; if (preview) preview.classList.remove('busy'); toast(errMsg(er), 'err'); });
    });
  });
  b.querySelector('#fs-save').onclick = async e => {
    const button = e.currentTarget;
    const d = {};
    button.disabled = true;
    try {
      for (const f of fields) {
        const el = b.querySelector(`[name="${f.k}"]`);
        if (!el) continue;
        if (f.type === 'image') {
          const file = el.files?.[0];
          if (file) d[f.k] = el._data || await prepareImage(file);
        } else {
          d[f.k] = f.type === 'checkbox' ? el.checked : el.value;
        }
      }
      await onSave(d);
      b.remove();
    } catch (er) {
      if (er.message !== 'x') toast(errMsg(er), 'err');
      button.disabled = false;
    }
  };
  return b;
}
const sw = (on, id) => `<button class="sw ${on ? 'on' : ''}" data-sw="${id}" aria-pressed="${on}"></button>`;
function themeSeg(lbl = ['Avto', "Yorug'", "Qorong'u"]) {
  const cur = themeMode();
  return `<div class="seg" id="themeSeg">${[['auto', lbl[0], 'auto'], ['light', lbl[1], 'sun'], ['dark', lbl[2], 'moon']].map(([k, l, i]) => `<button data-th="${k}" class="${cur === k ? 'on' : ''}">${ic(i)}<span>${l}</span></button>`).join('')}</div>`;
}
function bindTheme(root = document) {
  root.querySelectorAll('[data-th]').forEach(b => b.onclick = () => { setTheme(b.dataset.th); tap(); root.querySelectorAll('[data-th]').forEach(x => x.classList.toggle('on', x === b)); });
}
const STATUS_UZ = { NEW: 'Yangi', ACCEPTED: 'Qabul qilindi', PREPARING: 'Tayyorlanmoqda', READY_FOR_PICKUP: 'Tayyor', COURIER_ASSIGNED: 'Kuryer biriktirildi', PICKED_UP: "Yo'lda", DELIVERED: 'Yetkazildi', REJECTED: 'Rad etildi', CANCELLED: 'Bekor qilindi', DELIVERY_FAILED: 'Yetkazilmadi', REFUNDED: 'Qaytarildi', AWAITING_PAYMENT: "To'lov kutilmoqda", PAYMENT_EXPIRED: "To'lanmadi" };
const STATUS_RU = { NEW: 'Новый', ACCEPTED: 'Принят', PREPARING: 'Готовится', READY_FOR_PICKUP: 'Готов', COURIER_ASSIGNED: 'Курьер назначен', PICKED_UP: 'В пути', DELIVERED: 'Доставлен', REJECTED: 'Отклонён', CANCELLED: 'Отменён', DELIVERY_FAILED: 'Не доставлен', REFUNDED: 'Возврат', AWAITING_PAYMENT: 'Ожидает оплаты', PAYMENT_EXPIRED: 'Не оплачен' };
const STATUS_EMOJI = { NEW: '🆕', ACCEPTED: '✅', PREPARING: '👨‍🍳', READY_FOR_PICKUP: '📦', COURIER_ASSIGNED: '🛵', PICKED_UP: '🚚', DELIVERED: '🎉', REJECTED: '❌', CANCELLED: '🚫', DELIVERY_FAILED: '⚠️', REFUNDED: '💸', AWAITING_PAYMENT: '💳', PAYMENT_EXPIRED: '⌛' };
const stLabel = (s, lang = 'uz') => (lang === 'ru' ? STATUS_RU : STATUS_UZ)[s] || s;
const stClass = s => s === 'DELIVERED' ? 'ok' : ['REJECTED', 'CANCELLED', 'DELIVERY_FAILED', 'REFUNDED', 'PAYMENT_EXPIRED'].includes(s) ? 'bad' : (s === 'NEW' || s === 'AWAITING_PAYMENT') ? 'warn' : '';
const STATUS_IC = { NEW: 'bell', ACCEPTED: 'check', PREPARING: 'utensils', READY_FOR_PICKUP: 'box', COURIER_ASSIGNED: 'truck', PICKED_UP: 'truck', DELIVERED: 'check', REJECTED: 'close', CANCELLED: 'close', DELIVERY_FAILED: 'clock', REFUNDED: 'wallet', AWAITING_PAYMENT: 'wallet', PAYMENT_EXPIRED: 'clock' };
const badge = (s, lang) => `<span class="badge ${stClass(s)}">${ic(STATUS_IC[s] || 'clock')}${esc(stLabel(s, lang))}</span>`;
function bars(series) {
  const mx = Math.max(1, ...series.map(x => x.revenue));
  return `<div class="bars">${series.map(x => `<div><i style="height:${Math.max(3, x.revenue / mx * 100)}%"></i>${x.date.slice(8)}</div>`).join('')}</div>`;
}
function nav(items, cur, onGo) {
  const n = $('#nav'); n.innerHTML = `<div>${items.map(i => `<a data-go="${i.id}" class="${cur === i.id ? 'on' : ''}">${ic(i.icon)}<span>${esc(i.label)}</span>${i.n ? `<em class="n" style="font-style:normal">${i.n}</em>` : ''}</a>`).join('')}</div>`;
  n.querySelectorAll('[data-go]').forEach(a => a.onclick = () => { tap(); onGo(a.dataset.go); });
  const badge = items.reduce((s, i) => s + (i.n || 0), 0);
  if (badge > (nav._n || 0)) n.querySelector('em.n')?.classList.add('bump');
  nav._n = badge;
}


/* ---------- fasl effektlari (faqat mijoz ilovasida): qish-qor, bahor-yomg'ir, yoz-yulduzcha, kuz-xazon ---------- */
(function seasonFx(){
  if (APP_KIND !== 'user') return;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const cv = document.createElement('canvas'); cv.id = 'snow'; cv.setAttribute('aria-hidden', 'true');
  document.body.appendChild(cv);
  const cx = cv.getContext('2d'); if (!cx) return;
  let W = 0, H = 0, dpr = 1, parts = [], raf = 0, last = 0, sprites = [], key = '', season = 'winter', on = true;
  const rnd = (a, b) => a + Math.random() * (b - a);
  const pick = a => a[Math.floor(Math.random() * a.length)];
  const isDark = () => document.documentElement.dataset.theme === 'dark';
  const K = 4;
  const canvasFor = size => { const px = Math.ceil(size * dpr * K), c = document.createElement('canvas'); c.width = c.height = px; const g = c.getContext('2d'); g.translate(px / 2, px / 2); g.scale(dpr * K, dpr * K); return [c, g]; };

  // QISH: 6 nurli shoxchali qor parchasi
  function snowSprite(size, dark) {
    const [c, g] = canvasFor(size);
    const R = size / 2 - 0.7, lw = Math.max(0.7, size * 0.075);
    const arm = () => { g.beginPath(); g.moveTo(0, 0); g.lineTo(R, 0);
      const br = (p, l, a) => { const x = R * p, L = R * l; g.moveTo(x, 0); g.lineTo(x + L * Math.cos(a), -L * Math.sin(a)); g.moveTo(x, 0); g.lineTo(x + L * Math.cos(a), L * Math.sin(a)); };
      br(0.38, 0.30, 1.0); br(0.66, 0.24, 1.0); br(0.98, 0.14, 0.9); g.stroke(); };
    const draw = (color, w) => { g.strokeStyle = color; g.lineWidth = w; g.lineCap = 'round'; g.lineJoin = 'round'; for (let n = 0; n < 6; n++) { g.save(); g.rotate(n * Math.PI / 3); arm(); g.restore(); } };
    if (dark) draw('#eef4ff', lw); else { draw('rgba(96,130,170,.75)', lw * 1.9); draw('#ffffff', lw * 0.8); }
    return c;
  }
  // BAHOR: yomg'ir
  function petalSprite(size, dark, col) {
    const [c, g] = canvasFor(size); const s = size / 2 - 0.6;
    g.beginPath(); g.moveTo(0, -s);
    g.bezierCurveTo(s * 0.95, -s * 0.75, s * 0.85, s * 0.55, 0, s);
    g.bezierCurveTo(-s * 0.85, s * 0.55, -s * 0.95, -s * 0.75, 0, -s);
    g.closePath();
    const gr = g.createLinearGradient(0, -s, 0, s); gr.addColorStop(0, col[0]); gr.addColorStop(1, col[1]);
    g.fillStyle = gr; g.fill();
    g.lineWidth = Math.max(0.5, size * 0.05); g.strokeStyle = dark ? 'rgba(255,255,255,.35)' : 'rgba(214,80,125,.55)'; g.stroke();
    g.beginPath(); g.moveTo(0, -s * 0.9); g.lineTo(0, -s * 0.45); g.strokeStyle = 'rgba(255,255,255,.65)'; g.lineWidth = Math.max(.5, size * .04); g.stroke();
    return c;
  }
  // KUZ: xazon barg
  function leafSprite(size, dark, col) {
    const [c, g] = canvasFor(size); const s = size / 2 - 0.6;
    g.beginPath(); g.moveTo(0, -s);
    g.bezierCurveTo(s * 1.0, -s * 0.5, s * 0.9, s * 0.45, 0, s * 0.85);
    g.bezierCurveTo(-s * 0.9, s * 0.45, -s * 1.0, -s * 0.5, 0, -s);
    g.closePath();
    const gr = g.createLinearGradient(-s, -s, s, s); gr.addColorStop(0, col[0]); gr.addColorStop(1, col[1]);
    g.fillStyle = gr; g.fill();
    g.lineWidth = Math.max(0.5, size * 0.045); g.strokeStyle = dark ? 'rgba(255,255,255,.28)' : 'rgba(120,60,10,.55)'; g.stroke();
    g.beginPath(); g.moveTo(0, -s * 0.85); g.lineTo(0, s * 1.15);
    for (const y of [-0.35, 0, 0.35]) { g.moveTo(0, s * y); g.lineTo(s * 0.5, s * (y - 0.28)); g.moveTo(0, s * y); g.lineTo(-s * 0.5, s * (y - 0.28)); }
    g.strokeStyle = 'rgba(90,40,5,.55)'; g.lineWidth = Math.max(.45, size * .04); g.stroke();
    return c;
  }
  // YOZ: quyoshli yulduzcha (4 nurli) + yumshoq nur
  function glintSprite(size, dark, col) {
    const [c, g] = canvasFor(size); const s = size / 2 - 0.4;
    const gl = g.createRadialGradient(0, 0, 0, 0, 0, s); gl.addColorStop(0, col + 'cc'); gl.addColorStop(0.35, col + '55'); gl.addColorStop(1, col + '00');
    g.fillStyle = gl; g.beginPath(); g.arc(0, 0, s, 0, 6.2832); g.fill();
    g.beginPath(); g.moveTo(0, -s); g.quadraticCurveTo(0, 0, s, 0); g.quadraticCurveTo(0, 0, 0, s); g.quadraticCurveTo(0, 0, -s, 0); g.quadraticCurveTo(0, 0, 0, -s); g.closePath();
    g.fillStyle = dark ? '#fff6c8' : '#fff'; g.fill();
    g.lineWidth = Math.max(.5, size * .05); g.strokeStyle = dark ? 'rgba(255,214,80,.9)' : 'rgba(230,140,0,.9)'; g.stroke();
    return c;
  }
  const PETALS = [['#ffe3ec', '#ffb3cc'], ['#ffd0df', '#ff94b8'], ['#fff1f5', '#ffc7d9']];
  const LEAVES = [['#ffb347', '#e8741a'], ['#ff7a4d', '#c93a22'], ['#ffd45a', '#e89b17'], ['#d98a3d', '#9b5420']];
  const GLINT = ['#ffd54a', '#ffbf3a', '#ffe58a'];
  const CFG = {
    winter: { sizes: [7, 10, 13, 17], n: [22, 50, 12000] },
    spring: { sizes: [1], n: [130, 280, 2300] },
    autumn: { sizes: [13, 17, 22], n: [20, 34, 14000] },
    summer: { sizes: [8, 11, 15], n: [20, 36, 13000] },
  };
  function build() {
    const dark = isDark(); key = season + (dark ? 'd' : 'l');
    const sz = CFG[season].sizes;
    if (season === 'winter') sprites = sz.map(s => [snowSprite(s, dark)]);
    else if (season === 'spring') sprites = [[null]];
    else if (season === 'autumn') sprites = sz.map(s => LEAVES.map(c => leafSprite(s, dark, c)));
    else sprites = sz.map(s => GLINT.map(c => glintSprite(s * 1.6, dark, c)));
  }
  let splashes = [];
  const RAIN_VX = -90;
  const mkRain = top => { const d = Math.random(); return { x: rnd(-60, W + 60), y: top ? rnd(-H * 0.3, 0) : rnd(0, H), len: 11 + d * 20, vy: 560 + d * 460, w: 0.9 + d * 1.0, a: 0.3 + d * 0.45 }; };
  const mk = top => {
    if (season === 'spring') return mkRain(top);
    const cfg = CFG[season], si = Math.floor(Math.random() * cfg.sizes.length), size = cfg.sizes[si] * rnd(0.85, 1.15);
    const base = { x: rnd(0, W), si, vi: Math.floor(Math.random() * sprites[si].length), size, ph: rnd(0, 6.28), rot: rnd(0, 6.28), fl: rnd(0, 6.28), tw: rnd(0, 6.28) };
    if (season === 'winter') {
      const q = Math.random(), s2 = q < 0.3 ? 0 : q < 0.65 ? 1 : q < 0.9 ? 2 : 3, sz2 = cfg.sizes[s2] * rnd(0.85, 1.15), d = sz2 / 17;
      return { ...base, si: s2, size: sz2, y: top ? rnd(-H * 0.2, 0) - sz2 : rnd(0, H), vy: 14 + d * 22 + rnd(0, 10), sw: rnd(0.4, 1), amp: 16, rv: rnd(-0.6, 0.6), a: 0.5 + d * 0.4, fv: 0 };
    }
    if (season === 'spring') return { ...base, y: top ? -size - rnd(0, H * 0.2) : rnd(0, H), vy: rnd(22, 40), sw: rnd(0.5, 1.2), amp: 30, rv: rnd(-1.2, 1.2), a: rnd(0.75, 0.95), fv: rnd(1.5, 3) };
    if (season === 'autumn') return { ...base, y: top ? -size - rnd(0, H * 0.2) : rnd(0, H), vy: rnd(26, 46), sw: rnd(0.6, 1.4), amp: 42, rv: rnd(-1.6, 1.6), a: rnd(0.85, 1), fv: rnd(1.2, 2.6) };
    // yoz: sekin suzuvchi yulduzcha, miltillaydi
    return { ...base, y: rnd(0, H), vy: rnd(-12, 6), sw: rnd(0.3, 0.8), amp: 22, rv: rnd(-0.25, 0.25), a: 1, fv: 0, tws: rnd(1.2, 2.8) };
  };
  function fill() { splashes = []; const c = CFG[season].n; parts = Array.from({ length: Math.round(Math.min(c[1], Math.max(c[0], W * H / c[2]))) }, () => mk(false)); }
  function resize() { dpr = Math.min(window.devicePixelRatio || 1, 2); W = innerWidth; H = innerHeight; cv.width = W * dpr; cv.height = H * dpr; cx.setTransform(dpr, 0, 0, dpr, 0, 0); build(); fill(); }
  function rainFrame(dt) {
    const dark = isDark(), rgb = dark ? '190,215,255' : '62,110,185';
    cx.lineCap = 'round';
    for (const p of parts) {
      p.y += p.vy * dt; p.x += RAIN_VX * (p.vy / 700) * dt;
      if (p.y > H + 10) { if (Math.random() < 0.18) splashes.push({ x: p.x, y: H - rnd(2, 10), t: 0 }); Object.assign(p, mkRain(true)); }
      const k = RAIN_VX / p.vy;
      cx.strokeStyle = `rgba(${rgb},${p.a})`; cx.lineWidth = p.w;
      cx.beginPath(); cx.moveTo(p.x, p.y); cx.lineTo(p.x - k * p.len, p.y - p.len); cx.stroke();
    }
    splashes = splashes.filter(s => (s.t += dt) < 0.45);
    for (const s of splashes) {
      const r = s.t / 0.45; cx.strokeStyle = `rgba(${rgb},${0.5 * (1 - r)})`; cx.lineWidth = 1;
      cx.beginPath(); cx.ellipse(s.x, s.y, 2 + r * 9, 1 + r * 3, 0, 0, 6.2832); cx.stroke();
    }
  }
  function frame(t) {
    const dt = Math.min(0.05, (t - last) / 1000 || 0.016); last = t;
    if (key !== season + (isDark() ? 'd' : 'l')) build();
    cx.clearRect(0, 0, W, H);
    if (season === 'spring') { rainFrame(dt); raf = requestAnimationFrame(frame); return; }
    for (const p of parts) {
      p.y += p.vy * dt; p.ph += p.sw * dt; p.rot += p.rv * dt; p.fl += p.fv * dt;
      const x = p.x + Math.sin(p.ph) * p.amp;
      if (p.vy > 0 ? p.y - p.size > H : p.y + p.size < 0) { Object.assign(p, mk(true)); if (season === 'summer') p.y = p.vy < 0 ? H + p.size : -p.size; }
      let alpha = p.a;
      cx.save(); cx.translate(x, p.y);
      if (season === 'summer') { p.tw += p.tws * dt; alpha = 0.25 + 0.75 * Math.pow((Math.sin(p.tw) + 1) / 2, 1.6); const sc = 0.7 + 0.5 * alpha; cx.scale(sc, sc); cx.rotate(p.rot); }
      else { cx.rotate(p.rot); if (season !== 'winter') cx.scale(1, 0.35 + 0.65 * Math.abs(Math.cos(p.fl))); }
      cx.globalAlpha = alpha;
      const im = sprites[p.si][p.vi % sprites[p.si].length], sz = season === 'summer' ? p.size * 1.6 : p.size;
      cx.drawImage(im, -sz / 2, -sz / 2, sz, sz);
      cx.restore();
    }
    raf = requestAnimationFrame(frame);
  }
  const start = () => { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } };
  const stop = () => { cancelAnimationFrame(raf); raf = 0; };
  addEventListener('resize', resize);
  document.addEventListener('visibilitychange', () => document.hidden ? stop() : (on && start()));
  const apply = (isOn, s) => {
    on = !!isOn;
    if (s && CFG[s] && s !== season) { season = s; build(); fill(); }
    cv.style.display = on ? '' : 'none'; if (on) start(); else stop();
  };
  window.setSnow = isOn => { store.set('gg_snow', isOn ? '1' : '0'); apply(isOn); };
  window.setSeason = s => { store.set('gg_season', s); apply(on, s); };
  const month = new Date(Date.now() + 5 * 3600e3).getUTCMonth() + 1;
  season = store.get('gg_season', '') || (month === 12 || month <= 2 ? 'winter' : month <= 5 ? 'spring' : month <= 8 ? 'summer' : 'autumn');
  if (!CFG[season]) season = 'winter';
  resize();
  apply(store.get('gg_snow', '1') !== '0', season);
  const sync = () => api('/settings').then(s => { store.set('gg_snow', s.snow ? '1' : '0'); store.set('gg_season', s.season_eff); apply(s.snow, s.season_eff); }).catch(() => {});
  sync();
  document.addEventListener('visibilitychange', () => { if (!document.hidden) sync(); });
})();


/* ---------- Yandex Maps / Navigator: marshrut ---------- */
const yaUrl = (to, from) => {
  if (!to) return '';
  if (to.lat != null && to.lon != null) return `https://yandex.com/maps/?rtext=${from && from.lat != null ? from.lat + ',' + from.lon : ''}~${to.lat},${to.lon}&rtt=auto`;
  return to.text ? `https://yandex.com/maps/?text=${encodeURIComponent(to.text + ', G\'ijduvon')}` : '';
};
const yaNavi = to => to && to.lat != null ? `yandexnavi://build_route_on_map?lat_to=${to.lat}&lon_to=${to.lon}` : '';
function mapBtns(o) {
  const p = o.partner || {}, home = { lat: o.lat, lon: o.lon, text: o.address_text };
  const toP = p.lat != null && o.status === 'COURIER_ASSIGNED';
  const dest = toP ? { lat: p.lat, lon: p.lon } : home;
  const from = toP ? null : (p.lat != null ? { lat: p.lat, lon: p.lon } : null);
  const web = yaUrl(dest, from), navi = yaNavi(dest.lat != null ? dest : null);
  if (!web) return '';
  return `<div class="map-btns"><a class="btn s sec" target="_blank" rel="noopener" href="${esc(web)}">${ic('map')} ${toP ? 'Hamkorga yo\'l' : 'Yandex xarita'}</a>${navi ? `<a class="btn s sec" href="${esc(navi)}">${ic('truck')} Navigator</a>` : ''}</div>`;
}
