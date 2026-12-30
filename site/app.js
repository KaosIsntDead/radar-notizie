"use strict";
const $ = id => document.getElementById(id);
const ZONE = "Europe/Rome", HOUR = 3600e3;
const TABS = [["", "Tutte"], ["LMT", "LMT"], ["CRM", "CRM"], ["BA", "BA"], ["OKLO", "OKLO"], ["WAR", "Guerra"], ["AI", "AI"], ["NUC", "Nucleare"]];
const NAMES = Object.fromEntries(TABS);
const COMPANIES = ["LMT", "CRM", "BA", "OKLO"];
const RANK = { low: 0, medium: 1, high: 2 };
const PAGE = 60;

let news = null, tab = "", hour = null, shown = PAGE, seen = "", busy = false, current = "";

const store = {   // in navigazione privata il salvataggio può mancare
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* si continua senza */ } },
  del(k) { try { localStorage.removeItem(k); } catch { /* si continua senza */ } },
};
const fmt = o => { const f = new Intl.DateTimeFormat("it-IT", { timeZone: ZONE, ...o }); return d => f.format(new Date(d)); };
const clock = fmt({ hour: "2-digit", minute: "2-digit" });
const hourOf = d => Number(new Intl.DateTimeFormat("en-GB", { timeZone: ZONE, hour: "2-digit", hourCycle: "h23" }).format(new Date(d)));
const dayName = fmt({ weekday: "long", day: "numeric", month: "long" });

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;   // mai HTML: i titoli arrivano da fuori
  return n;
}

// Stessa derivazione di vault.link_key: il telefono conserva questa chiave, mai la password.
async function linkKey(password) {
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: new TextEncoder().encode("radar-notizie-link"), iterations: 600000 }, base, 256);
  return btoa(String.fromCharCode(...new Uint8Array(bits))).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

async function open(box, password) {
  const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveKey"]);
  const key = await crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt: bytes(box.salt), iterations: box.rounds },
    base, { name: "AES-GCM", length: 256 }, false, ["decrypt"]);
  const raw = await crypto.subtle.decrypt({ name: "AES-GCM", iv: bytes(box.iv) }, key, bytes(box.data));
  return new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
}

/* Face ID o impronta. La chiave dell'archivio sta dentro la passkey (campo user.id): il telefono la restituisce
   solo dopo aver riconosciuto la persona, anche all'icona sulla schermata Home, che su iPhone non vede i dati di Safari. */
const toBytes = k => Uint8Array.from(atob(k.replaceAll("-", "+").replaceAll("_", "/")), c => c.charCodeAt(0));
const toKey = b => btoa(String.fromCharCode(...new Uint8Array(b))).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
const random = () => crypto.getRandomValues(new Uint8Array(32));

async function canUseFace() {
  try { return await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable(); } catch { return false; }
}

async function enableFace() {
  $("enable").disabled = true;
  try {
    await navigator.credentials.create({ publicKey: {
      challenge: random(), rp: { id: location.hostname, name: "Radar notizie" },
      user: { id: toBytes(current), name: "Radar notizie", displayName: "Radar notizie" },
      pubKeyCredParams: [{ type: "public-key", alg: -7 }, { type: "public-key", alg: -257 }],
      authenticatorSelection: { authenticatorAttachment: "platform", residentKey: "required", requireResidentKey: true, userVerification: "required" },
    } });
    store.set("face", "1");
    $("offer").hidden = true;
  } catch {
    $("offer-text").textContent = "Non attivato. Se hai aperto l'app dentro Telegram, apri il link in Safari o Chrome e riprova.";
  } finally { $("enable").disabled = false; }
}

async function openWithFace() {
  $("lock-error").textContent = "";
  let found;
  try {
    found = await navigator.credentials.get({ publicKey: { challenge: random(), rpId: location.hostname, userVerification: "required", allowCredentials: [] } });
  } catch { found = null; }
  if (!found?.response?.userHandle?.byteLength)
    return lock("Non riconosciuto. La prima volta apri il link del messaggio Telegram in Safari o Chrome e premi Attiva.");
  store.set("face", "1");
  load(toKey(found.response.userHandle), true);
}

function lock(message = "") {
  canUseFace().then(yes => { $("face").hidden = !yes; if (!yes) $("other").open = true; });
  $("app").hidden = true;
  $("lock").hidden = false;
  $("lock-error").textContent = message;
}

function warn(text) { $("warning").textContent = text; $("warning").hidden = !text; }

async function load(key, fromLink = false) {
  if (busy) return;
  busy = true;
  $("refresh").disabled = true;
  $("refresh").textContent = "Aggiorno";
  try {
    let box;
    try {
      const r = await fetch("news.json", { cache: "no-store" });
      if (r.status === 404) return lock("Non ci sono ancora notizie. Avvia il primo controllo su GitHub, poi riapri l'app.");
      if (!r.ok) throw 0;
      box = await r.json();
    } catch {
      if (!news) return lock("Non riesco a scaricare le notizie. Controlla la connessione e riprova.");
      return warn("Non riesco a scaricare le notizie. Controlla la connessione: qui sotto vedi le ultime ricevute.");
    }
    let data;
    try { data = await open(box, key); }
    catch {
      if (store.get("key") === key) store.del("key");
      return lock(fromLink ? "La password è cambiata. Apri il link dell'ultimo messaggio Telegram e riattiva Face ID o l'impronta." : "Password sbagliata. Controlla maiuscole e spazi.");
    }
    current = key;
    store.set("key", key);
    if (!news) { seen = store.get("seen") || data.checked; }
    news = data;
    store.set("seen", data.checked);
    $("lock").hidden = true;
    $("app").hidden = false;
    render();
    if (!store.get("face")) canUseFace().then(yes => { $("offer").hidden = !yes; });
  } finally {
    busy = false;
    $("refresh").disabled = false;
    $("refresh").textContent = "Aggiorna";
  }
}

function nextCheck(from) {
  let t = Math.floor(from / HOUR) * HOUR + 7 * 60e3;
  while (t <= from || (hourOf(t) > 3 && hourOf(t) < 8)) t += HOUR;
  return t;
}

const visible = i => (!tab || i.tags.includes(tab)) && (!$("only").checked || i.level === "high");
const weight = i => [RANK[i.level], +i.official, +i.tags.some(t => COMPANIES.includes(t)), i.domains.length];
const heavier = (a, b) => { const x = weight(a), y = weight(b); for (let n = 0; n < 4; n++) if (x[n] !== y[n]) return y[n] - x[n]; return a.published < b.published ? 1 : -1; };

function row(i) {
  const li = el("li", `item ${i.level}`), side = el("div"), time = el("time", "", clock(i.published)), body = el("div");
  time.dateTime = i.published;
  side.append(time);
  if (i.found > seen) side.append(el("span", "new", "Nuova"));
  const h = el("h3"), a = el("a", "", i.title);
  if (/^https?:\/\//.test(i.url)) { a.href = i.url; a.target = "_blank"; a.rel = "noopener noreferrer"; }
  h.append(a);
  body.append(h);
  if (i.summary) body.append(el("p", "text", i.summary));
  const meta = el("p", "meta"), more = i.domains.length - 1;
  meta.append(el("span", "kind", i.kind), ` (${i.tags.map(t => NAMES[t]).join(", ")}). ${i.source}${more > 0 ? ` e ${more === 1 ? "un altro sito" : `altri ${more} siti`}` : ""}`);
  if (i.level === "high") meta.prepend(el("span", "kind", "Importante: "));
  body.append(meta);
  li.append(side, body);
  return li;
}

function section(title, items) {
  const s = el("section"), ol = el("ol");
  ol.append(...items.map(row));
  s.append(el("h2", "", title), ol);
  return s;
}

function drawStrip(items) {
  const end = Math.floor(Date.now() / HOUR) * HOUR, cells = [];
  for (let n = 23; n >= 0; n--) cells.push({ start: end - n * HOUR, all: 0, top: 0 });
  for (const i of items) {
    const c = cells[Math.floor((Date.parse(i.published) - cells[0].start) / HOUR)];
    if (c) { c.all++; if (i.level === "high") c.top++; }
  }
  const max = Math.max(4, ...cells.map(c => c.all));
  $("strip").replaceChildren(...cells.map(c => {
    const h = hourOf(c.start), b = el("button", h % 6 === 0 ? "tick" : ""), col = el("span", "col");
    b.type = "button";
    b.setAttribute("aria-pressed", hour === c.start);
    b.setAttribute("aria-label", `Ore ${h}: ${c.all} notizie, ${c.top} importanti`);
    for (const [cls, n] of [["top", c.top], ["rest", c.all - c.top]]) if (n) {
      const bar = el("span", cls);
      bar.style.height = `${Math.max(3, 60 * n / max)}px`;
      col.append(bar);
    }
    b.append(col, el("span", "hour", h % 6 === 0 ? String(h) : ""));
    b.onclick = () => { hour = hour === c.start ? null : c.start; shown = PAGE; render(); };
    return b;
  }));
}

function render() {
  const now = Date.now(), checked = Date.parse(news.checked), all = news.items;
  $("checked").textContent = `Controllato alle ${clock(checked)}, prossimo verso le ${clock(nextCheck(now))}`;
  const down = news.sources.filter(s => !s.ok);
  const late = now - checked > 2.5 * HOUR && ![4, 5, 6, 7, 8, 9].includes(hourOf(now));
  warn(late ? `Ultimo controllo ${dayName(checked)} alle ${clock(checked)}. GitHub potrebbe averne saltato qualcuno.`
    : news.telegram ? `Le notifiche Telegram non partono: ${news.telegram}.`
    : down.length ? `Fonti che non rispondono: ${down.map(s => s.name).join(", ")}.` : "");

  const today = now - 24 * HOUR;
  $("tabs").replaceChildren(...TABS.map(([id, name]) => {
    const b = el("button", "", name), n = all.filter(i => (!id || i.tags.includes(id)) && i.level === "high" && Date.parse(i.published) > today).length;
    b.type = "button";
    b.setAttribute("aria-pressed", tab === id);
    if (n) { const c = el("span", "", n); c.setAttribute("aria-label", `${n} importanti nelle ultime 24 ore`); b.append(c); }
    b.onclick = () => { tab = id; shown = PAGE; render(); };
    return b;
  }));

  let items = all.filter(visible);
  drawStrip(items);
  const out = [];
  if (hour !== null) {
    items = items.filter(i => { const t = Date.parse(i.published); return t >= hour && t < hour + HOUR; });
    if (items.length) out.push(section(`Dalle ${clock(hour)} alle ${clock(hour + HOUR)}`, items));
  } else {
    const top = items.filter(i => Date.parse(i.published) > today && i.level === "high").sort(heavier).slice(0, 5);
    if (top.length) out.push(section("Da leggere prima", top));
    const rest = items.filter(i => !top.includes(i)), days = new Map(), labels = [dayName(now), dayName(now - 24 * HOUR)];
    for (const i of rest.slice(0, shown)) {
      const d = dayName(i.published), k = d === labels[0] ? "Oggi" : d === labels[1] ? "Ieri" : d[0].toUpperCase() + d.slice(1);
      days.has(k) ? days.get(k).push(i) : days.set(k, [i]);
    }
    for (const [k, v] of days) out.push(section(k, v));
    if (rest.length > shown) {
      const b = el("button", "more", `Mostra altre ${Math.min(PAGE, rest.length - shown)}`);
      b.type = "button";
      b.onclick = () => { shown += PAGE; render(); };
      out.push(b);
    }
  }
  if (!out.length) out.push(el("p", "empty", $("only").checked ? "Nessuna notizia importante qui. Togli il filtro per vedere le altre."
    : hour !== null ? "Nessuna notizia in quest'ora. Tocca di nuovo la barra per tornare all'elenco." : "Nessuna notizia negli ultimi 7 giorni."));
  $("list").replaceChildren(...out);

  $("sources").replaceChildren(...news.sources.map(s => {
    const li = el("li");
    li.append(el("strong", "", s.name), ": ", el("span", s.ok ? "" : "bad", s.ok ? `funziona, ${s.count} trovate nell'ultimo controllo` : `non risponde (${s.note})`));
    if (s.ok && s.note) li.append(`. Nota: ${s.note}`);
    if (!s.ok && s.last_ok) li.append(`. Funzionava ${dayName(s.last_ok)} alle ${clock(s.last_ok)}`);
    return li;
  }));
}

$("unlock").onsubmit = async e => { e.preventDefault(); $("lock-error").textContent = "Apro..."; load(await linkKey($("password").value)); };
$("refresh").onclick = () => load(current);
$("face").onclick = openWithFace;
$("enable").onclick = enableFace;
$("later").onclick = () => { store.set("face", "no"); $("offer").hidden = true; };
$("only").onchange = () => { shown = PAGE; render(); };
$("forget").onclick = () => { store.del("key"); current = ""; $("password").value = ""; news = null; history.replaceState(null, "", location.pathname); lock(); };
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && news && Date.now() - Date.parse(news.checked) > HOUR) load(current);
});

async function start() {
  const link = new URLSearchParams(location.hash.slice(1)).get("k");
  if (link) {
    // Su iPhone l'icona nella schermata Home non condivide i dati con Safari: deve conservare l'indirizzo completo.
    if ("standalone" in navigator) document.querySelector("link[rel=manifest]")?.remove();
    else history.replaceState(null, "", location.pathname);
    return load(link, true);
  }
  const old = store.get("password");      // versione precedente
  if (old) { store.del("password"); return load(await linkKey(old)); }
  const key = store.get("key");
  key ? load(key) : lock();
}
window.addEventListener("hashchange", () => { if (location.hash.includes("k=")) start(); });
start();
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
