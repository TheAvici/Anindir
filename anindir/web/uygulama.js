"use strict";
/* Anindir arayüzü. Sunucu: anindir/sunucu.py (aynı makinede, 127.0.0.1). */

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

/* ======================================================================== yardımcılar */

/* Sabit SVG ikonları (yalnızca bu sabitler innerHTML ile basılır). */
const IKONLAR = {
  link: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
  pano: '<path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1"/>',
  ayar: '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
  guc: '<path d="M18.36 6.64a9 9 0 1 1-12.73 0"/><line x1="12" y1="2" x2="12" y2="12"/>',
  klasor: '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
  kapat: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
  yenile: '<polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>',
  indir: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
  gonder: '<rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M12 7v7"/><polyline points="9 11 12 14 15 11"/>',
  film: '<rect x="2" y="2" width="20" height="20" rx="2.18"/><line x1="7" y1="2" x2="7" y2="22"/><line x1="17" y1="2" x2="17" y2="22"/><line x1="2" y1="12" x2="22" y2="12"/>',
  duraklat: '<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>',
  oynat: '<polygon points="6 4 20 12 6 20 6 4"/>',
  altyazi: '<rect x="2" y="5" width="20" height="14" rx="2.5"/><line x1="6" y1="13" x2="11" y2="13"/><line x1="14" y1="13" x2="18" y2="13"/><line x1="6" y1="16" x2="15" y2="16"/>',
  cop: '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4h6v2"/>',
};
const svg = (ad) => `<svg viewBox="0 0 24 24">${IKONLAR[ad]}</svg>`;
function ikon(ad) {
  const s = document.createElement("span");
  s.className = "ik";
  s.innerHTML = svg(ad);
  return s;
}
$$("[data-ikon]").forEach((e) => {
  if (e.classList.contains("ik")) e.innerHTML = svg(e.dataset.ikon);
  else e.prepend(ikon(e.dataset.ikon));
});

function el(etiket, ozellik = {}, ...cocuklar) {
  const e = document.createElement(etiket);
  for (const [k, v] of Object.entries(ozellik)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "dataset") Object.assign(e.dataset, v);
    else if (k === "style") e.style.cssText = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "hidden" || k === "disabled" || k === "title") e[k] = v;
    else e.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of cocuklar.flat()) if (c !== null && c !== undefined && c !== false) e.append(c);
  return e;
}

async function api(yol, veri) {
  const ayar = veri === undefined
    ? { method: "GET" }
    : { method: "POST", headers: { "Content-Type": "application/json", "X-Anindir": "1" }, body: JSON.stringify(veri) };
  const r = await fetch(yol, ayar);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.hata || `Bir sorun oldu (HTTP ${r.status}).`);
  return j;
}

function bildirim(metin, { hata = false, eylem = null, sure = null } = {}) {
  const b = el("div", { class: "bildirim" + (hata ? " hata" : ""), role: "status" }, el("span", {}, metin),
    eylem && el("button", { type: "button", onclick: () => { b.remove(); eylem.fn(); } }, eylem.ad));
  $("#bildirimler").append(b);
  while ($("#bildirimler").children.length > 4) $("#bildirimler").firstChild.remove();
  setTimeout(() => b.remove(), sure ?? (hata ? 8000 : 4500));
}

/* Masaüstü bildirimi (tarayıcı izni varsa ve ayarlarda açıksa). */
function masaustuBildir(baslik, metin) {
  if (!ayarlar.bildirim || !("Notification" in window) || Notification.permission !== "granted") return;
  try {
    const n = new Notification(baslik, { body: metin, icon: "/simge.svg", tag: "anindir-" + baslik });
    n.onclick = () => { window.focus(); n.close(); };
  } catch { /* bazı tarayıcılar sekme arka plandayken izin vermez */ }
}
function bildirimIzniIste() {
  if (ayarlar.bildirim && "Notification" in window && Notification.permission === "default") {
    Notification.requestPermission().catch(() => {});
  }
}

function boyut(b) {
  if (!b) return "0 MB";
  const birim = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (b >= 1024 && i < birim.length - 1) { b /= 1024; i++; }
  return `${b.toFixed(i >= 2 ? 1 : 0)} ${birim[i]}`;
}
function sure(sn) {
  sn = Math.max(0, Math.round(sn));
  if (sn < 60) return `${sn} sn`;
  const dk = Math.round(sn / 60);
  return dk < 60 ? `${dk} dk` : `${Math.floor(dk / 60)} sa ${dk % 60} dk`;
}
const kaliteAdi = (q) => (q >= 2160 ? "4K" : q >= 1440 ? "2K" : `${q}p`);
const yaz = (eleman, metin) => { if (eleman.textContent !== metin) eleman.textContent = metin; };

/* Anime adına göre sabit renkli baş harf rozeti */
function monogram(ad) {
  let h = 0;
  for (const c of ad) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const renk = `hsl(${h % 360} 55% 38%)`;
  const harfler = ad.replace(/[^\p{L}\p{N} ]/gu, "").split(/\s+/).filter(Boolean).slice(0, 2).map((s) => s[0]).join("").toUpperCase();
  return el("span", { class: "monogram", style: `background:${renk}` }, harfler || "?");
}

/* Segment (tek seçimli düğme grubu) */
function segment(secenekler, deger, degisti, ek = "") {
  const kap = el("div", { class: "segment " + ek });
  const isaretle = (d) => kap.querySelectorAll("button").forEach((b) => b.classList.toggle("aktif", b.dataset.deger === String(d)));
  for (const s of secenekler) {
    kap.append(el("button", { type: "button", dataset: { deger: String(s.deger) }, title: s.ipucu,
      onclick: () => { isaretle(s.deger); degisti(s.deger); } }, s.ad));
  }
  isaretle(deger);
  return kap;
}

function onayla(baslik, metin, evet, tehlikeli = false) {
  return new Promise((coz) => {
    $("#onayBaslik").textContent = baslik;
    $("#onayMetin").textContent = metin;
    $("#onayEvet").textContent = evet;
    $("#onayEvet").className = "btn " + (tehlikeli ? "tehlike" : "ana");
    const d = $("#onayDlg");
    let bitti = false;
    const bitir = (sonuc) => { if (bitti) return; bitti = true; d.close(); coz(sonuc); };
    $("#onayEvet").onclick = () => bitir(true);
    $("#onayHayir").onclick = () => bitir(false);
    d.onclose = () => bitir(false);
    d.showModal();
    $("#onayHayir").focus();
  });
}

/* ======================================================================== durum */
let ayarlar = {};
let bilgi = null;
let sezon = null;
const secim = { kalite: null, ses: null, altyazilar: [] };
let secili = new Set();
let isler = [];
let sonIs = new Map();
let gonderimler = {};
let yenilemeler = {};
let kutuphane = { animeler: [], disk: null };
let kSecili = new Set();
let telefon = "yok";      // yok | kontrol | bagli | sorun
let kapatildi = false;

async function ayarKaydet(degisen) {
  try { ayarlar = await api("/api/ayarlar", degisen); }
  catch (e) { bildirim(e.message, { hata: true }); }
}

/* ======================================================================== sekmeler */
function aktifSekme() { return $("#sekme-indir").hidden ? "liste" : "indir"; }
function sekmeAc(ad) {
  $$(".sekme").forEach((b) => b.classList.toggle("aktif", b.dataset.sekme === ad));
  $("#sekme-indir").hidden = ad !== "indir";
  $("#sekme-liste").hidden = ad !== "liste";
  aksiyonGuncelle();
  gonderBarGuncelle();
  if (ad === "liste") kutuphaneYukle();
  window.scrollTo({ top: 0 });
}
$$(".sekme").forEach((b) => b.addEventListener("click", () => sekmeAc(b.dataset.sekme)));

/* ======================================================================== link getirme */
async function getir(link, { devam = false } = {}) {
  link = String(link || "").trim();
  if (!link) return $("#link").focus();
  $("#link").value = link;
  if (aktifSekme() !== "indir") sekmeAc("indir");
  const btn = $("#getirBtn");
  btn.disabled = true;
  btn.replaceChildren(el("span", { class: "donen" }));
  try {
    const yeni = await api("/api/bilgi", { link });
    bilgi = yeni;
    sezon = bilgi.secili_sezon;
    secili = new Set();
    if (bilgi.secili_bolum && !bilgi.film) {
      // "devam": son indirilenden sonraki, henüz indirilmemiş ilk bölümü seç; sezon bittiyse sonraki sezona geç
      const yeniMi = (b) => !b.indirildi && !b.silindi;
      let hedef = devam ? sezonBolumleri().find((b) => b.numara > bilgi.secili_bolum && yeniMi(b))?.numara : bilgi.secili_bolum;
      if (devam && !hedef) {
        const sonraki = [...bilgi.sezonlar].sort((a, b) => a.numara - b.numara)
          .find((s) => s.numara > sezon && s.bolumler.some(yeniMi));
        if (sonraki) { sezon = sonraki.numara; hedef = sonraki.bolumler.find(yeniMi).numara; }
      }
      if (hedef) { secili.add(hedef); if (devam) { bilgi.secili_sezon = sezon; bilgi.secili_bolum = hedef; } }
      else if (devam) bildirim("Bu animenin yayınlanan bütün bölümlerini zaten indirmişsin.");
    }
    izgaraSecim.capaSifirla();
    ayarlar = await api("/api/ayarlar");
    $("#ilkIpucu").hidden = !!ayarlar.kullanici_id;
    animeCiz();
  } catch (err) {
    bildirim(err.message, { hata: true });
  } finally {
    btn.disabled = false;
    btn.textContent = "Getir";
  }
}
$("#araForm").addEventListener("submit", (e) => { e.preventDefault(); getir($("#link").value); });
$("#link").addEventListener("paste", () => setTimeout(() => {
  if (/anizium\./i.test($("#link").value)) getir($("#link").value);
}, 0));
$("#yapistirBtn").addEventListener("click", async () => {
  try {
    const metin = (await navigator.clipboard.readText()).trim();
    if (!metin) throw new Error();
    getir(metin);
  } catch {
    $("#link").focus();
    bildirim("Panoya erişilemedi. Linki Ctrl+V ile yapıştır.");
  }
});
/* Sayfanın herhangi bir yerine Ctrl+V ile ya da sürükle-bırak ile link */
document.addEventListener("paste", (e) => {
  const hedef = e.target;
  if (hedef.closest && hedef.closest("input, textarea, dialog")) return;
  const metin = (e.clipboardData?.getData("text") || "").trim();
  if (/anizium\./i.test(metin)) { e.preventDefault(); getir(metin); }
});
let surukleSayac = 0;
document.addEventListener("dragenter", (e) => { if ([...e.dataTransfer.types].some((t) => t.startsWith("text"))) { surukleSayac++; document.body.classList.add("birakiliyor"); } });
document.addEventListener("dragleave", () => { if (--surukleSayac <= 0) { surukleSayac = 0; document.body.classList.remove("birakiliyor"); } });
document.addEventListener("dragover", (e) => e.preventDefault());
document.addEventListener("drop", (e) => {
  e.preventDefault();
  surukleSayac = 0;
  document.body.classList.remove("birakiliyor");
  const metin = (e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text/plain") || "").trim().split(/\s+/)[0];
  if (/anizium\./i.test(metin)) getir(metin);
  else if (metin) bildirim("Bu bir Anizium linki değil.", { hata: true });
});

/* ======================================================================== anime görünümü */
function sezonBolumleri() {
  return (bilgi.sezonlar.find((s) => s.numara === sezon) || { bolumler: [] }).bolumler;
}

function varsayilanKalite() {
  const liste = bilgi.kaliteler;
  if (!liste.length) return null;
  const tercih = ayarlar.kalite;
  if (!tercih) return liste[0];
  return liste.find((q) => q <= tercih) ?? liste[liste.length - 1];
}

function animeCiz() {
  $("#bosDurum").hidden = true;
  $("#kisayolIpucu").hidden = true;
  $("#anime").hidden = false;
  $("#animeAd").textContent = bilgi.ad;
  document.title = `${bilgi.ad} · Anindir`;

  secim.kalite = varsayilanKalite();
  $("#kaliteSec").replaceChildren(bilgi.kaliteler.length
    ? segment(bilgi.kaliteler.map((q) => ({ deger: q, ad: kaliteAdi(q) })), secim.kalite,
        (q) => { secim.kalite = q; ayarKaydet({ kalite: q }); ozetGuncelle(); })
    : el("span", { class: "sabit" }, "—"));

  secim.ses = bilgi.varsayilan.ses || (bilgi.sesler[0] && bilgi.sesler[0].grup) || null;
  $("#sesKutu").hidden = !bilgi.sesler.length;
  $("#sesSec").replaceChildren(bilgi.sesler.length > 1
    ? segment(bilgi.sesler.map((s) => ({ deger: s.grup, ad: s.ad })), secim.ses,
        (g) => { secim.ses = g; ayarKaydet({ ses: g }); ozetGuncelle(); })
    : el("span", { class: "sabit" }, bilgi.sesler[0] ? bilgi.sesler[0].ad : ""));

  secim.altyazilar = [...bilgi.varsayilan.altyazilar];
  altyazilariCiz(false);

  $("#bolumKart").hidden = bilgi.film;
  $("#filmKart").hidden = !bilgi.film;
  if (bilgi.film) $("#filmDurum").textContent = bilgi.film_indirildi ? "✓ Zaten indirilmiş" : "İndirmeye hazır";
  sezonCiz();
}

/* Sezon sekmeleri + o sezonun bölümleri (seçenekler korunur) */
function sezonCiz() {
  const sezonKutu = $("#sezonlar");
  sezonKutu.hidden = bilgi.film || bilgi.sezonlar.length < 2;
  sezonKutu.replaceChildren(...bilgi.sezonlar.map((s) => el("button", {
    class: "hap" + (s.numara === sezon ? " aktif" : ""), type: "button",
    onclick: () => { sezon = s.numara; secili = new Set(); izgaraSecim.capaSifirla(); sezonCiz(); },
  }, `${s.numara}. Sezon`)));
  if (!bilgi.film) {
    const n = bilgi.secili_bolum;
    const numaralar = sezonBolumleri().map((b) => b.numara);
    const sonrasi = $("#sonrasiBtn");
    sonrasi.hidden = !(n && sezon === bilgi.secili_sezon && numaralar.length && n < Math.max(...numaralar));
    sonrasi.textContent = `${n}. bölümden itibaren`;
    izgaraCiz();
  }
  altBilgiGuncelle();
  aksiyonGuncelle();
}

function altyazilariCiz(hepsi) {
  const sira = (g) => (g === "tr" ? 0 : g === "en" ? 1 : 2);
  const tum = [...bilgi.altyazilar].sort((a, b) => sira(a.grup) - sira(b.grup));
  const gorunen = hepsi ? tum : tum.filter((a, i) => i < 2 || secim.altyazilar.includes(a.grup));
  const kutu = $("#altyaziSec");
  if (!tum.length) return kutu.replaceChildren(el("span", { class: "sabit" }, "Yok"));
  kutu.replaceChildren(...gorunen.map((a) => el("button", {
    type: "button", class: "cip" + (secim.altyazilar.includes(a.grup) ? " aktif" : ""),
    onclick: (e) => {
      const i = secim.altyazilar.indexOf(a.grup);
      if (i >= 0) secim.altyazilar.splice(i, 1); else secim.altyazilar.push(a.grup);
      secim.altyazilar.sort((x, y) => sira(x) - sira(y));
      e.currentTarget.classList.toggle("aktif", i < 0);
      ayarKaydet({ altyazilar: secim.altyazilar });
      ozetGuncelle();
    },
  }, a.ad)));
  const gizli = tum.length - gorunen.length;
  if (gizli > 0) kutu.append(el("button", { type: "button", class: "cip", onclick: () => altyazilariCiz(true) }, `+${gizli} dil`));
}

/* ======================================================================== kutucuk seçimi (ortak) */
/* Tıkla (aç/kapa), basılı tutup sürükle (aralık seç/kaldır), Shift+tıkla (son tıklanandan buraya kadar seç),
   klavyede Enter/Boşluk. Hem bölüm ızgarasında hem kütüphanede kullanılır. */
let aktifSurukleme = null;
window.addEventListener("pointerup", () => { if (aktifSurukleme) aktifSurukleme.bitir(); });
window.addEventListener("pointercancel", () => { if (aktifSurukleme) aktifSurukleme.iptal(); });

function secimKur(kap, { sira, al, koy, anahtar }) {
  let surukle = null;
  let capa = null;
  const kontrol = {
    suruklemede: () => !!surukle,
    capaSifirla: () => { capa = null; },
    bitir: () => { if (surukle) { capa = surukle.bas; surukle = null; } aktifSurukleme = null; },
    iptal: () => { surukle = null; aktifSurukleme = null; },
  };
  function uygula(n) {
    const liste = sira();
    const [i, j] = [liste.indexOf(surukle.bas), liste.indexOf(n)].sort((a, b) => a - b);
    if (i < 0) return;
    const s = new Set(surukle.taban);
    for (const x of liste.slice(i, j + 1)) surukle.mod ? s.add(x) : s.delete(x);
    koy(s);
  }
  kap.addEventListener("pointerdown", (e) => {
    const k = e.target.closest(".karo");
    if (!k || e.button !== 0 || !kap.contains(k)) return;
    e.preventDefault();
    const n = anahtar(k);
    const mevcut = al();
    surukle = e.shiftKey && capa !== null && sira().includes(capa)
      ? { mod: true, bas: capa, taban: new Set(mevcut) }
      : { mod: !mevcut.has(n), bas: n, taban: new Set(mevcut) };
    aktifSurukleme = kontrol;
    uygula(n);
  });
  kap.addEventListener("pointermove", (e) => {
    if (!surukle) return;
    const k = document.elementFromPoint(e.clientX, e.clientY)?.closest?.(".karo");
    if (k && kap.contains(k)) uygula(anahtar(k));
  });
  kap.addEventListener("click", (e) => {  // klavyeden gelen tıklama (detail 0)
    const k = e.target.closest(".karo");
    if (!k || e.detail !== 0) return;
    const n = anahtar(k);
    const s = new Set(al());
    s.has(n) ? s.delete(n) : s.add(n);
    capa = n;
    koy(s);
  });
  return kontrol;
}

/* ======================================================================== bölüm ızgarası (İndir) */
const karolar = new Map();
const izgara = $("#izgara");
const izgaraSecim = secimKur(izgara, {
  sira: () => sezonBolumleri().map((b) => b.numara),
  al: () => secili,
  koy: (s) => { secili = s; secimGuncelle(); },
  anahtar: (k) => Number(k.dataset.no),
});

function gorunumSecici(hedef) {
  return segment([{ deger: "adli", ad: "Adlarıyla", ipucu: "Bölüm adlarını göster" }, { deger: "kompakt", ad: "Kompakt", ipucu: "Sadece numaralar" }],
    ayarlar.gorunum || "adli",
    async (g) => { await ayarKaydet({ gorunum: g }); gorunumUygula(); }, "kucuk");
}
function gorunumUygula() {
  const adli = (ayarlar.gorunum || "adli") === "adli";
  $$(".izgara").forEach((i) => i.classList.toggle("adli", adli));
  $("#gorunumSec").replaceChildren(gorunumSecici());
}

function izgaraCiz() {
  karolar.clear();
  const suAn = bilgi.secili_sezon === sezon ? bilgi.secili_bolum : null;
  izgara.replaceChildren(...sezonBolumleri().map((b) => {
    const dolgu = el("span", { class: "dolgu" });
    const baslik = (b.ad ? `${b.numara}. ${b.ad}` : `${b.numara}. bölüm`) + (b.silindi ? " · indirip silmiştin" : "");
    const k = el("button", { type: "button", class: "karo", dataset: { no: b.numara }, title: baslik },
      el("span", { class: "no" }, String(b.numara)), el("span", { class: "ad" }, b.ad || `${b.numara}. bölüm`), dolgu,
      b.numara === suAn ? el("span", { class: "su-an", title: "Linkteki bölüm" }) : null);
    karolar.set(b.numara, { k, dolgu, b });
    return k;
  }));
  gorunumUygula();
  secimGuncelle();
  const ilk = [...secili][0];
  if (ilk && karolar.has(ilk)) karolar.get(ilk).k.scrollIntoView({ block: "nearest" });
}

izgara.addEventListener("pointerover", (e) => {
  const k = e.target.closest(".karo");
  const b = k && karolar.get(Number(k.dataset.no))?.b;
  if (b) $("#bolumAdi").textContent = `${b.numara}. bölüm${b.ad ? " · " + b.ad : ""}`;
});
izgara.addEventListener("pointerleave", () => altBilgiGuncelle());

function indirildiMi(numara) {
  const b = karolar.get(numara)?.b;
  if (b && (b.indirildi || b.silindi)) return true;  // silinen: indirilip izlenmiş, "indirilmeyenler"e girmez
  const is = sonIs.get(isAnahtari(sezon, numara));
  return !!(is && is.durum === "tamam");
}

$("#tumuBtn").addEventListener("click", () => { secili = new Set(sezonBolumleri().map((b) => b.numara)); secimGuncelle(); });
$("#kalanBtn").addEventListener("click", () => {
  secili = new Set(sezonBolumleri().map((b) => b.numara).filter((n) => !indirildiMi(n)));
  secimGuncelle();
  if (!secili.size) bildirim("Bu sezonun tüm bölümleri zaten indirilmiş.");
});
$("#sonrasiBtn").addEventListener("click", () => {
  secili = new Set(sezonBolumleri().map((b) => b.numara).filter((n) => n >= bilgi.secili_bolum && !indirildiMi(n)));
  secimGuncelle();
});
$("#temizleSecimBtn").addEventListener("click", () => { secili = new Set(); secimGuncelle(); });
$("#aralik").addEventListener("keydown", (e) => {
  if (e.key !== "Enter") return;
  e.preventDefault();
  const numaralar = sezonBolumleri().map((b) => b.numara);
  const mevcut = new Set(numaralar);
  const [enAz, enCok] = [Math.min(...numaralar), Math.max(...numaralar)];
  let eklenen = 0;
  for (const parca of e.target.value.split(",")) {
    const [a, b] = parca.split("-").map((x) => parseInt(x, 10));
    if (!Number.isFinite(a)) continue;
    const son = Number.isFinite(b) ? b : a;  // "15" tek bölüm, "1-12" aralık, "12-1" de olur
    for (let n = Math.max(Math.min(a, son), enAz); n <= Math.min(Math.max(a, son), enCok); n++) {
      if (mevcut.has(n)) { secili.add(n); eklenen++; }
    }
  }
  if (!eklenen) bildirim("Bu aralıkta bölüm yok.", { hata: true });
  else e.target.value = "";
  secimGuncelle();
});

function secimGuncelle() {
  for (const [n, { k }] of karolar) k.classList.toggle("secili", secili.has(n));
  karoDurumlari();
  if (!izgaraSecim.suruklemede()) altBilgiGuncelle();
  aksiyonGuncelle();
}

function altBilgiGuncelle() {
  if (!bilgi) return;
  const bolumler = bilgi.film ? [] : sezonBolumleri();
  const indirilen = bolumler.filter((b) => indirildiMi(b.numara)).length;
  $("#animeAlt").textContent = bilgi.film
    ? "Film"
    : [`${sezon}. sezon`, `${bolumler.length} bölüm`, indirilen ? `${indirilen} indirildi` : ""].filter(Boolean).join(" · ");
  $("#bolumAdi").textContent = "Tıkla ya da basılı tutup sürükleyerek seç · Shift ile aralık";
}

function ozetGuncelle() {
  if (!bilgi) return;
  $("#kaliteNot").hidden = !(secim.kalite >= 1440);
  const ses = (bilgi.sesler.find((s) => s.grup === secim.ses) || {}).ad;
  const alt = secim.altyazilar.map((g) => (bilgi.altyazilar.find((a) => a.grup === g) || {}).ad).filter(Boolean);
  $("#secimOzet").textContent = [
    secim.kalite ? kaliteAdi(secim.kalite) : null,
    ses,
    alt.length ? `${alt.join(", ")} altyazı` : "altyazısız",
  ].filter(Boolean).join(" · ");
}

function aksiyonGuncelle() {
  const goster = !!bilgi && aktifSekme() === "indir";
  $("#aksiyon").hidden = !goster;
  if (!goster) return;
  const n = bilgi.film ? 1 : secili.size;
  $("#secimSayi").textContent = bilgi.film ? "Film" : n ? `${n} bölüm seçildi` : "Bölüm seç";
  $("#indirBtn").disabled = !n;
  ozetGuncelle();
}

$("#indirBtn").addEventListener("click", async () => {
  const bolumler = bilgi.film ? [] : [...secili].sort((a, b) => a - b);
  const adlar = {};
  for (const n of bolumler) adlar[n] = karolar.get(n)?.b.ad || "";
  try {
    const r = await api("/api/indir", {
      anime_id: bilgi.anime_id, ad: bilgi.ad, u: bilgi.u, plan: bilgi.plan,
      sezon: bilgi.film ? null : sezon, bolumler, adlar,
      hane: bilgi.film ? null : (bilgi.sezonlar.find((s) => s.numara === sezon) || {}).hane,
      ses: secim.ses, kalite: secim.kalite, altyazilar: secim.altyazilar,
    });
    bildirim(r.eklenen ? `${r.eklenen} bölüm indirme sırasına eklendi.` : "Seçilenler zaten sırada.",
      { eylem: { ad: "İndirilenler'i göster", fn: () => sekmeAc("liste") } });
    bildirimIzniIste();
    secili = new Set();
    if (!bilgi.film) secimGuncelle();
    durumYenile();
  } catch (err) {
    bildirim(err.message, { hata: true });
  }
});

/* ======================================================================== "Kaldığın yerden devam et" */
function devamCiz() {
  // diskteki bölümler + indirip sildiklerin (izlediklerin): silmek "kaldığın yer"i unutturmaz
  const harita = new Map();
  const ekle = (anime, anime_id, son, bolumler, diskte) => {
    const x = harita.get(anime) || { anime, anime_id: null, son: 0, bolumler: [], diskte: 0 };
    x.anime_id = x.anime_id || anime_id;
    x.son = Math.max(x.son, son || 0);
    x.bolumler.push(...bolumler);
    x.diskte += diskte;
    harita.set(anime, x);
  };
  for (const a of kutuphane.animeler) {
    const bs = a.bolumler.filter((b) => b.bolum != null);
    if (bs.length) ekle(a.anime, a.anime_id, a.son, bs, bs.length);
  }
  for (const g of kutuphane.gecmis || []) ekle(g.anime, g.anime_id, g.son, g.bolumler, 0);
  const animeler = [...harita.values()].filter((a) => a.anime_id && a.bolumler.length).sort((a, b) => b.son - a.son).slice(0, 6);
  $("#devamBolumu").hidden = !animeler.length;
  $("#nasilBaslik").hidden = !animeler.length;
  $("#devamListe").replaceChildren(...animeler.map((a) => {
    const son = a.bolumler.reduce((x, y) => ((y.sezon * 10000 + y.bolum) > (x.sezon * 10000 + x.bolum) ? y : x));
    return el("button", { type: "button", class: "devam-kart", title: "Sonraki bölümü seçili aç",
      onclick: () => getir(`https://anizium.co/watch/${a.anime_id}?season=${son.sezon}&episode=${son.bolum}`, { devam: true }) },
      monogram(a.anime),
      el("div", { class: "metin" }, el("b", {}, a.anime),
        el("span", {}, `Son: ${son.sezon}. sezon ${son.bolum}. bölüm · ${a.diskte ? `${a.diskte} bölüm bilgisayarda` : "bilgisayarda bölüm yok"}`)),
      el("span", { class: "ok" }, "Devam →"));
  }));
}

/* ======================================================================== indirme kuyruğu */
const isAnahtari = (sez, bol) => `${bilgi ? bilgi.anime_id : ""}-${sez}-${bol}`;

function karoDurumlari() {
  if (!bilgi || bilgi.film) return;
  for (const [n, { k, dolgu, b }] of karolar) {
    const i = sonIs.get(isAnahtari(sezon, n));
    const durum = i ? i.durum : null;
    k.classList.toggle("indirildi", b.indirildi || durum === "tamam");
    k.classList.toggle("silindi", !!b.silindi && !b.indirildi && durum !== "tamam");
    k.classList.toggle("sirada", durum === "bekliyor");
    k.classList.toggle("hatali", durum === "hata");
    const iniyor = durum === "indiriliyor" || durum === "birlestiriliyor";
    dolgu.style.width = iniyor ? `${durum === "birlestiriliyor" ? 100 : i.toplam ? (i.indirilen * 100) / i.toplam : 2}%` : "0";
  }
}

const DURUM_ADI = { bekliyor: "Sırada", indiriliyor: "İniyor", birlestiriliyor: "Hazırlanıyor…", tamam: "Bitti", hata: "Hata", iptal: "Duraklatıldı" };
const isElemanlari = new Map();

function isKartiOlustur(i) {
  const e = { id: i.id };
  e.rozet = el("div", { class: "is-rozet" });
  e.ad = el("div", { class: "is-ad" });
  e.durum = el("div", { class: "is-durum" });
  e.alt = el("div", { class: "is-alt" });
  e.cubukIc = el("div");
  e.mesaj = el("div", { class: "is-mesaj" });
  const islem = (yol) => api(yol, { id: i.id }).then(durumYenile).catch((err) => bildirim(err.message, { hata: true }));
  e.duraklat = el("button", { class: "btn sade kucuk ikon", title: "Duraklat", onclick: () => islem("/api/iptal") }, ikon("duraklat"));
  e.tekrar = el("button", { class: "btn kucuk", onclick: () => islem("/api/tekrar") }, ikon("oynat"), "Devam et");
  e.kaldir = el("button", { class: "btn sade kucuk ikon", title: "Listeden kaldır (yarım inen kısım da silinir)", onclick: () => islem("/api/kaldir") }, ikon("kapat"));
  e.kok = el("div", { class: "is" },
    e.rozet,
    el("div", {}, el("div", { class: "is-ust" }, e.ad, e.durum), e.alt, el("div", { class: "cubuk" }, e.cubukIc), e.mesaj),
    el("div", { class: "is-aksiyon" }, e.tekrar, e.duraklat, e.kaldir));
  return e;
}

function isKartiGuncelle(e, i) {
  e.kok.className = "is " + i.durum;
  yaz(e.rozet, i.sezon != null ? `E${String(i.bolum).padStart(2, "0")}` : "Film");
  yaz(e.ad, i.ad || i.etiket);
  const parcalar = [];
  if (i.sezon != null) parcalar.push(`${i.sezon}. sezon ${i.bolum}. bölüm${i.bolum_adi ? " · " + i.bolum_adi : ""}`);
  if (i.bilgi) parcalar.push(i.bilgi);
  yaz(e.alt, parcalar.join(" · "));

  let yuzde = i.toplam ? (i.indirilen * 100) / i.toplam : 0;
  if (i.durum === "birlestiriliyor") yuzde = 100;
  e.cubukIc.style.width = `${yuzde}%`;
  let durum = DURUM_ADI[i.durum] || i.durum;
  if (i.durum === "indiriliyor" && i.toplam) {
    durum = `%${Math.floor(yuzde)} · ${boyut(i.hiz)}/s`;
    if (i.hiz > 0) {
      const kalan = (i.toplam - i.indirilen) / i.hiz;
      durum += kalan < 1 ? " · az kaldı" : ` · ${sure(kalan)} kaldı`;
    }
  }
  yaz(e.durum, durum);

  const mesaj = i.durum === "hata" || (i.mesaj && !(i.durum === "indiriliyor" && i.mesaj.startsWith("başlatılıyor"))) ? i.mesaj : "";
  yaz(e.mesaj, mesaj || "");
  e.mesaj.className = "is-mesaj" + (i.durum === "hata" ? " hata" : "");
  e.mesaj.hidden = !mesaj;

  e.duraklat.hidden = !(i.durum === "bekliyor" || i.durum === "indiriliyor");
  e.tekrar.hidden = e.kaldir.hidden = !(i.durum === "hata" || i.durum === "iptal");
  yaz(e.tekrar.lastChild, i.durum === "hata" ? "Tekrar dene" : "Devam et");
}

/* "Şu an iniyor": sadece bitmemiş işler. Biten bölümler kütüphaneye geçer. */
function listeCiz() {
  const kutu = $("#isler");
  const goruldu = new Set();
  const bitmemis = isler.filter((i) => i.durum !== "tamam");
  [...bitmemis].reverse().forEach((i, sira) => {  // en yeni üstte
    let e = isElemanlari.get(i.id);
    if (!e) { e = isKartiOlustur(i); isElemanlari.set(i.id, e); }
    isKartiGuncelle(e, i);
    if (kutu.children[sira] !== e.kok) kutu.insertBefore(e.kok, kutu.children[sira] || null);
    goruldu.add(i.id);
  });
  for (const [id, e] of isElemanlari) if (!goruldu.has(id)) { e.kok.remove(); isElemanlari.delete(id); }
  $("#kuyrukBolum").hidden = !bitmemis.length;

  const say = (d) => isler.filter((i) => i.durum === d).length;
  const iniyor = say("indiriliyor") + say("birlestiriliyor");
  const hiz = isler.reduce((t, i) => t + (i.durum === "indiriliyor" ? i.hiz : 0), 0);
  const ozet = [];
  if (iniyor) ozet.push(`${iniyor} iniyor · ${boyut(hiz)}/s`);
  if (say("bekliyor")) ozet.push(`${say("bekliyor")} sırada`);
  if (say("iptal")) ozet.push(`${say("iptal")} duraklatıldı`);
  if (say("hata")) ozet.push(`${say("hata")} hata`);
  $("#ozet").replaceChildren(...ozet.map((p) => el("span", {}, p)));
  $("#duraklatBtn").hidden = !(iniyor || say("bekliyor"));
  $("#devamBtn").hidden = !say("iptal");
  $("#hataTekrarBtn").hidden = !say("hata");

  // sekme sayacı, üstteki ince ilerleme çizgisi ve sekme başlığında yüzde
  const aktif = isler.filter((i) => ["bekliyor", "indiriliyor", "birlestiriliyor"].includes(i.durum));
  $("#sayac").hidden = !aktif.length;
  $("#sayac").textContent = String(aktif.length);
  const toplam = aktif.reduce((t, i) => t + (i.toplam || 0), 0);
  const inen = aktif.reduce((t, i) => t + (i.indirilen || 0), 0);
  const yuzde = aktif.length && toplam ? (inen * 100) / toplam : 0;
  $("#genelIlerleme").style.width = `${yuzde}%`;
  const ad = bilgi && aktifSekme() === "indir" ? `${bilgi.ad} · Anindir` : "Anindir";
  document.title = aktif.length ? `(%${Math.floor(yuzde)}) ${ad}` : ad;
  listeBosGuncelle();
}

$("#duraklatBtn").addEventListener("click", () => api("/api/tumunu-duraklat", {}).then(durumYenile).catch((e) => bildirim(e.message, { hata: true })));
$("#devamBtn").addEventListener("click", () => api("/api/tumunu-devam", {}).then(durumYenile).catch((e) => bildirim(e.message, { hata: true })));
$("#hataTekrarBtn").addEventListener("click", () => api("/api/tumunu-devam", { sadece_hatalar: true }).then(durumYenile).catch((e) => bildirim(e.message, { hata: true })));

function listeBosGuncelle() {
  $("#listeBos").hidden = kutuphane.animeler.length > 0 || isler.some((i) => i.durum !== "tamam");
}

/* ======================================================================== kütüphane */
const kKarolar = new Map();     // dosya yolu -> { k, dolgu, b }
let kKartlar = [];
let kutuphaneBekliyor = false;  // sürükleme sırasında yenileme ertelenir
let siralama = "son";

async function kutuphaneYukle() {
  if (aktifSurukleme) { kutuphaneBekliyor = true; return; }
  try { kutuphane = await api("/api/kutuphane"); } catch { return; }
  const mevcut = new Set(kutuphane.animeler.flatMap((a) => a.bolumler.map((b) => b.yol)));
  kSecili = new Set([...kSecili].filter((y) => mevcut.has(y)));
  kutuphaneCiz();
  devamCiz();
}
window.addEventListener("pointerup", () => { if (kutuphaneBekliyor) { kutuphaneBekliyor = false; setTimeout(kutuphaneYukle, 0); } });

const gonderildiMi = (b) => !!b.gonderildi || gonderimler[b.yol]?.durum === "gonderildi";
const telefondaEski = (b) => !!b.eski_gonderim && !gonderildiMi(b);
const gonderimSurer = (y) => ["bekliyor", "gonderiliyor"].includes(gonderimler[y]?.durum);

function karoBasligi(b) {
  const g = gonderimler[b.yol];
  return [
    b.bolum != null ? `${b.sezon}. sezon ${b.bolum}. bölüm${b.bolum_adi ? " · " + b.bolum_adi : ""}` : b.ad,
    boyut(b.boyut),
    g?.durum === "hata" ? `gönderilemedi: ${g.mesaj}` : g?.durum === "telefonda" ? g.mesaj
      : gonderildiMi(b) ? "✓ iPhone'a gönderildi" : telefondaEski(b) ? "iPhone'daki kopyası eski görünümde" : "",
    b.stil_guncel ? "" : "altyazı eski görünümde",
  ].filter(Boolean).join(" · ");
}

function gorunenAnimeler() {
  const ara = $("#kutuphaneAra").value.trim().toLocaleLowerCase("tr");
  let liste = kutuphane.animeler.filter((a) => !ara || a.anime.toLocaleLowerCase("tr").includes(ara)
    || a.bolumler.some((b) => (b.bolum_adi || "").toLocaleLowerCase("tr").includes(ara)));
  if (siralama === "ad") liste = [...liste].sort((a, b) => a.anime.localeCompare(b.anime, "tr"));
  if (siralama === "boyut") liste = [...liste].sort((a, b) => b.boyut - a.boyut);
  return liste;
}

function kutuphaneCiz() {
  const animeler = kutuphane.animeler;
  kKarolar.clear();
  const bolumSayisi = animeler.reduce((t, a) => t + a.bolumler.length, 0);
  const toplamBoyut = animeler.reduce((t, a) => t + a.boyut, 0);
  $("#kutuphaneBolum").hidden = !animeler.length;
  $("#kutuphaneOzet").textContent = `${animeler.length} anime · ${bolumSayisi} bölüm · ${boyut(toplamBoyut)}`;
  const d = kutuphane.disk;
  $("#disk").hidden = !d;
  if (d) {
    const dolu = (d.toplam - d.bos) / d.toplam;
    $("#disk .cubuk > div").style.width = `${Math.round(dolu * 100)}%`;
    $("#disk span").textContent = `Diskte ${boyut(d.bos)} boş (toplam ${boyut(d.toplam)})`;
    $("#disk").classList.toggle("az", d.bos < 5 * 1024 ** 3);
  }
  const gorunen = gorunenAnimeler();
  kKartlar = gorunen.map(animeKarti);
  $("#kutuphane").replaceChildren(...kKartlar.map((k) => k.kok));
  $("#aramaBos").hidden = !!gorunen.length || !animeler.length;
  gorunumUygula();
  listeBosGuncelle();
  kutuphaneDurumlari();
}
$("#kutuphaneAra").addEventListener("input", () => {
  kutuphaneCiz();
  // aramada görünmeyen bölümler seçili kalırsa farkında olmadan silinir ya da gönderilir
  const gorunen = new Set(kKarolar.keys());
  if ([...kSecili].some((y) => !gorunen.has(y))) { kSecili = new Set([...kSecili].filter((y) => gorunen.has(y))); kutuphaneDurumlari(); }
});
$("#siralaSec").replaceChildren(segment(
  [{ deger: "son", ad: "Son eklenen" }, { deger: "ad", ad: "A-Z" }, { deger: "boyut", ad: "Boyut" }], siralama,
  (s) => { siralama = s; kutuphaneCiz(); }, "kucuk"));

function animeKarti(a) {
  const cokSezon = new Set(a.bolumler.map((b) => b.sezon)).size > 1;
  const yollar = a.bolumler.map((b) => b.yol);
  const ozet = el("span");
  const alt = el("div", { class: "kutup-alt" });
  const altVarsayilan = "Tıkla ya da basılı tutup sürükleyerek seç · Shift ile aralık";
  alt.textContent = altVarsayilan;
  const izg = el("div", { class: "izgara" }, a.bolumler.map((b) => {
    const dolgu = el("span", { class: "dolgu" });
    const no = b.bolum == null ? "▶" : cokSezon ? `${b.sezon}·${b.bolum}` : String(b.bolum);
    const ad = b.bolum == null ? b.ad : (b.bolum_adi || `${b.bolum}. bölüm`);
    const k = el("button", { type: "button", class: "karo" + (b.bolum == null ? " genis" : ""), dataset: { yol: b.yol } },
      el("span", { class: "no" }, no), el("span", { class: "ad" }, ad), dolgu);
    if (b.bolum == null) k.querySelector(".ad").style.display = "block";
    kKarolar.set(b.yol, { k, dolgu, b });
    return k;
  }));
  izg.addEventListener("pointerover", (e) => {
    const k = e.target.closest(".karo");
    const b = k && kKarolar.get(k.dataset.yol)?.b;
    if (b) alt.textContent = karoBasligi(b);
  });
  izg.addEventListener("pointerleave", () => { alt.textContent = altVarsayilan; });
  secimKur(izg, {
    sira: () => yollar,
    al: () => kSecili,
    koy: (s) => { kSecili = s; kutuphaneDurumlari(); },
    anahtar: (k) => k.dataset.yol,
  });
  const secBtn = el("button", { class: "btn kucuk sade", type: "button", onclick: () => {
    const hepsi = yollar.every((y) => kSecili.has(y));
    const s = new Set(kSecili);
    yollar.forEach((y) => (hepsi ? s.delete(y) : s.add(y)));
    kSecili = s;
    kutuphaneDurumlari();
  } }, "Tümünü seç");
  const gonderilmeyenBtn = el("button", { class: "btn kucuk sade", type: "button", title: "iPhone'a henüz gönderilmemiş bölümleri seç", onclick: () => {
    const s = new Set(kSecili);
    yollar.forEach((y) => s.delete(y));
    a.bolumler.filter((b) => !gonderildiMi(b)).forEach((b) => s.add(b.yol));
    kSecili = s;
    kutuphaneDurumlari();
    if (a.bolumler.every(gonderildiMi)) bildirim("Bu animenin tüm bölümleri zaten iPhone'a gönderildi.");
  } }, "Gönderilmeyenler");
  const gonderBtn = el("button", { class: "btn kucuk", type: "button", title: "Daha önce gönderilmemiş tüm bölümleri iPhone'a gönder", onclick: () => {
    const gidecek = a.bolumler.filter((b) => !gonderildiMi(b) && !gonderimSurer(b.yol)).map((b) => b.yol);
    if (!gidecek.length) return bildirim("Bu animenin tüm bölümleri zaten iPhone'a gönderildi. Tekrar göndermek için bölümleri seç.");
    gonder(gidecek);
  } }, ikon("gonder"), "Tümünü gönder");
  const klasorBtn = el("button", { class: "btn sade kucuk ikon", type: "button", title: "Klasörde göster",
    onclick: () => api("/api/klasor-ac", { dosya: a.bolumler[0].yol }).catch(() => {}) }, ikon("klasor"));
  const kok = el("div", { class: "kutup" },
    el("div", { class: "kutup-bas" },
      el("div", { class: "kutup-baslik" }, monogram(a.anime), el("div", {}, el("b", {}, a.anime), ozet)),
      secBtn, gonderilmeyenBtn, gonderBtn, klasorBtn),
    izg, alt);
  return { kok, a, ozet, secBtn, yollar };
}

/* Kutucukların seçim/gönderim görünümü + kart özetleri + alttaki gönderme çubuğu */
function kutuphaneDurumlari() {
  for (const [y, { k, dolgu, b }] of kKarolar) {
    const g = gonderimler[y];
    k.classList.toggle("secili", kSecili.has(y));
    k.classList.toggle("gonderildi", gonderildiMi(b));
    k.classList.toggle("sirada", g?.durum === "bekliyor");
    k.classList.toggle("hatali", g?.durum === "hata");
    k.classList.toggle("gidiyor", g?.durum === "gonderiliyor");
    dolgu.style.width = g?.durum === "gonderiliyor" ? `${Math.max(2, g.yuzde)}%` : "0";
    const baslik = karoBasligi(b);
    if (k.title !== baslik) k.title = baslik;
  }
  for (const kart of kKartlar) {
    const gonderilen = kart.a.bolumler.filter(gonderildiMi).length;
    const parcalar = [`${kart.a.bolumler.length} bölüm`, boyut(kart.a.boyut)];
    if (gonderilen) parcalar.push(gonderilen === kart.a.bolumler.length ? "✓ hepsi iPhone'a gönderildi" : `${gonderilen} tanesi iPhone'a gönderildi`);
    yaz(kart.ozet, parcalar.join(" · "));
    yaz(kart.secBtn, kart.yollar.every((y) => kSecili.has(y)) ? "Seçimi kaldır" : "Tümünü seç");
  }
  gonderBarGuncelle();
  stilSeritGuncelle();
  yarimSeritGuncelle();
}

function yarimSeritGuncelle() {
  const yarim = kutuphane.yarim || [];
  $("#yarimSerit").hidden = !yarim.length;
  if (yarim.length) yaz($("#yarimBaslik"), `${yarim.length} yarım kalmış indirme · ${boyut(yarim.reduce((t, y) => t + y.boyut, 0))}`);
}
$("#yarimTemizleBtn").addEventListener("click", async () => {
  const yarim = kutuphane.yarim || [];
  const toplam = yarim.reduce((t, y) => t + y.boyut, 0);
  if (!(await onayla("Yarım indirmeler silinsin mi?", `${yarim.map((y) => `${y.anime} ${y.ad}`).join(", ")}. `
    + `Geri Dönüşüm Kutusu'na gider, ${boyut(toplam)} yer açılır. O bölümleri sonra yeniden indirirsen baştan iner.`, "Temizle", true))) return;
  try {
    const r = await api("/api/yarim-temizle", {});
    bildirim(`${boyut(r.bosalan)} yer açıldı.`);
    kutuphaneYukle();
  } catch (err) {
    bildirim(err.message, { hata: true });
  }
});

/* Altyazısı eski görünümde (ya da şimdiki ayarlardan farklı) olan bölümler: yeniden indirmeden güncelle. */
const eskiStiller = () => kutuphane.animeler.flatMap((a) => a.bolumler).filter((b) => !b.stil_guncel && !yenilemeSurer(b.yol));
const yenilemeSurer = (y) => ["bekliyor", "yenileniyor"].includes(yenilemeler[y]?.durum);
function stilSeritGuncelle() {
  const surenler = Object.values(yenilemeler).filter((y) => y.durum === "bekliyor" || y.durum === "yenileniyor");
  const eskiler = eskiStiller();
  const serit = $("#stilSerit");
  serit.hidden = !surenler.length && !eskiler.length;
  if (serit.hidden) return;
  serit.classList.toggle("calisiyor", !!surenler.length);
  $("#stilYenileBtn").hidden = !!surenler.length;
  if (surenler.length) {
    const toplam = Object.keys(yenilemeler).length;
    yaz($("#stilSeritBaslik"), `Altyazılar güncelleniyor… ${toplam - surenler.length}/${toplam}`);
    yaz($("#stilSeritAlt"), "Video yeniden indirilmiyor, birkaç saniye sürer.");
  } else {
    yaz($("#stilSeritBaslik"), `${eskiler.length} bölümün altyazısı eski görünümde`);
    yaz($("#stilSeritAlt"), "Yeni görünüm Anizium'daki gibi. Ayarlar'dan değiştirebilirsin. Yeniden indirme gerekmez.");
  }
}
$("#stilYenileBtn").addEventListener("click", async () => {
  const eskiler = eskiStiller();
  const gonderilmis = eskiler.filter(gonderildiMi).length;
  if (gonderilmis && !(await onayla(`${eskiler.length} bölümün altyazısı güncellensin mi?`,
    `${gonderilmis} tanesi iPhone'da eski görünümde duruyor; oradakiler kendiliğinden değişmez. `
    + "Yeni görünümü telefonda da istiyorsan önce VLC'de o bölümleri sil, sonra buradan tekrar gönder. "
    + "(VLC aynı bölümün ikinci kopyasını açmasın diye Anindir telefonda duranı göndermez.)",
    "Güncelle"))) return;
  try {
    await api("/api/stil-yenile", { dosyalar: eskiler.map((b) => b.yol) });
    durumYenile();
  } catch (err) {
    bildirim(err.message, { hata: true });
  }
});

function gonderBarGuncelle() {
  const listede = aktifSekme() === "liste";
  const surenler = Object.entries(gonderimler).filter(([, g]) => g.durum === "bekliyor" || g.durum === "gonderiliyor");
  const bar = $("#gonderBar");
  bar.hidden = !listede || (!kSecili.size && !surenler.length);
  if (bar.hidden) return;

  let surec = "";
  if (surenler.length) {
    const [yol, g] = surenler.find(([, x]) => x.durum === "gonderiliyor") || surenler[0];
    const b = kKarolar.get(yol)?.b;
    const ad = b ? (b.bolum != null ? `${b.anime} ${b.bolum}. bölüm` : b.ad) : yol.split(/[\\/]/).pop();
    const sirada = surenler.length - 1;
    surec = g.durum === "gonderiliyor" ? `Gönderiliyor: ${ad} %${Math.floor(g.yuzde)}` : `Sırada: ${ad}`;
    if (g.mesaj) surec += ` (${g.mesaj})`;
    if (sirada > 0) surec += ` · ${sirada} sırada`;
  }
  if (kSecili.size) {
    const toplam = [...kSecili].reduce((t, y) => t + (kKarolar.get(y)?.b.boyut || 0), 0);
    yaz($("#gonderBaslik"), `${kSecili.size} bölüm seçildi`);
    yaz($("#gonderAlt"), [boyut(toplam), surec].filter(Boolean).join(" · "));
  } else {
    yaz($("#gonderBaslik"), "iPhone'a gönderiliyor");
    yaz($("#gonderAlt"), `${surec} · VLC ve ekran açık kalsın`);
  }
  $("#seciliGonderBtn").hidden = $("#secimBirakBtn").hidden = $("#secimSilBtn").hidden = !kSecili.size;
  $("#gonderimDurdurBtn").hidden = !surenler.length;
}

$("#secimBirakBtn").addEventListener("click", () => { kSecili = new Set(); kutuphaneDurumlari(); });
$("#seciliGonderBtn").addEventListener("click", () => {
  const sirali = kutuphane.animeler.flatMap((a) => a.bolumler.map((b) => b.yol)).filter((y) => kSecili.has(y));
  gonder(sirali, true);
});
$("#gonderimDurdurBtn").addEventListener("click", () => api("/api/gonderimi-durdur", {}).then(durumYenile).catch((e) => bildirim(e.message, { hata: true })));
$("#secimSilBtn").addEventListener("click", async () => {
  const dosyalar = [...kSecili];
  const toplam = dosyalar.reduce((t, y) => t + (kKarolar.get(y)?.b.boyut || 0), 0);
  const tamam = await onayla(`${dosyalar.length} bölüm silinsin mi?`,
    `Dosyalar Geri Dönüşüm Kutusu'na taşınır ve ${boyut(toplam)} yer açılır. iPhone'a gönderdiklerin telefonda kalır.`, "Sil", true);
  if (!tamam) return;
  try {
    const r = await api("/api/sil", { dosyalar });
    bildirim(`${r.silinen} bölüm silindi, ${boyut(r.bosalan)} yer açıldı.`);
    kSecili = new Set();
    kutuphaneYukle();
  } catch (err) {
    bildirim(err.message, { hata: true });
  }
});

async function gonder(dosyalar, secimiTemizle = false) {
  if (!ayarlar.iphone_adres) return telefonAc();
  try {
    dosyalar.forEach((y) => gonderimBeklenen.add(y));
    const r = await api("/api/gonder", { dosyalar });
    bildirim(r.eklenen ? `${r.eklenen} bölüm iPhone'a gönderiliyor. VLC ve ekran açık kalsın.` : "Seçilenler zaten gönderiliyor.");
    bildirimIzniIste();
    if (secimiTemizle) kSecili = new Set();
    durumYenile();
  } catch (err) {
    bildirim(err.message, { hata: true });
    if (/iPhone'u bağla/.test(err.message)) telefonAc();
  }
}

/* ======================================================================== durum takibi */
let oncekiIsler = null;  // ilk yoklamada sadece kaydedilir (sayfa açılınca eski olaylar bildirilmesin)
let bitenSayisi = 0;
function isDegisiklikleri(yeni) {
  if (oncekiIsler === null) { oncekiIsler = new Map(yeni.map((i) => [i.id, i.durum])); return; }
  for (const i of yeni) {
    const once = oncekiIsler.get(i.id) || "yeni";  // eklendikten hemen sonra hataya düşen iş de bildirilsin
    if (once === i.durum) continue;
    if (i.durum === "tamam") bitenSayisi++;
    if (i.durum === "hata") {
      bildirim(`${i.etiket}: ${i.mesaj}`, { hata: true });
      masaustuBildir("İndirme hatası", `${i.etiket}: ${i.mesaj}`);
    }
  }
  const aktifVar = yeni.some((i) => ["bekliyor", "indiriliyor", "birlestiriliyor"].includes(i.durum));
  if (bitenSayisi && !aktifVar) {
    const metin = `${bitenSayisi} bölüm indirildi.`;
    bildirim(metin, { eylem: { ad: "Kütüphaneye git", fn: () => sekmeAc("liste") } });
    masaustuBildir("İndirme bitti", metin);
    bitenSayisi = 0;
  }
  oncekiIsler = new Map(yeni.map((i) => [i.id, i.durum]));
}

let oncekiGonderimler = {};
const gonderimBeklenen = new Set();  // bu sayfadan gönderilenler (ilk yoklamadan önce biten de sayılsın)
let gonderimTur = { ok: 0, telefonda: [], hata: [] };
function gonderimDegisiklikleri(yeni) {
  for (const [y, g] of Object.entries(yeni)) {
    const once = oncekiGonderimler[y]?.durum;
    if (once === g.durum || (!once && !gonderimBeklenen.has(y))) continue;
    if (["gonderildi", "telefonda", "hata"].includes(g.durum)) gonderimBeklenen.delete(y);
    if (g.durum === "gonderildi") { gonderimTur.ok++; telefonDurumu("bagli"); }
    if (g.durum === "telefonda") { gonderimTur.telefonda.push(g); telefonDurumu("bagli"); }
    if (g.durum === "hata") gonderimTur.hata.push({ yol: y, mesaj: g.mesaj });
  }
  const bekleyen = Object.values(yeni).find((g) => g.telefon_bekleniyor);
  if (bekleyen) telefonDurumu("sorun", bekleyen.mesaj);
  const surer = Object.values(yeni).some((g) => g.durum === "bekliyor" || g.durum === "gonderiliyor");
  const { ok, telefonda, hata } = gonderimTur;
  if (!surer && (ok || telefonda.length || hata.length)) {
    if (telefonda.length) {
      const eski = telefonda.some((g) => /eski görünümde/.test(g.mesaj));
      bildirim(`${telefonda.length} bölüm zaten iPhone'da olduğu için gönderilmedi.`
        + (eski ? " Yeni görünümü istiyorsan önce VLC'de eskilerini sil, sonra tekrar gönder." : ""));
    }
    if (hata.length) {
      if (hata.some((h) => /ulaşılamadı|bağlanılamadı|cevap vermedi/.test(h.mesaj))) telefonDurumu("sorun", hata[0].mesaj);
      const metin = `${ok ? `${ok} bölüm gönderildi, ` : ""}${hata.length} bölüm gönderilemedi: ${hata[0].mesaj}`;
      const tekrar = hata.map((h) => h.yol);
      bildirim(metin, { hata: true, sure: 15000, eylem: { ad: "Tekrar dene", fn: () => gonder(tekrar) } });
      masaustuBildir("iPhone'a gönderim yarım kaldı", metin);
    } else if (ok) {
      bildirim(`✓ ${ok} bölüm iPhone'a gönderildi. VLC'de izleyebilirsin.`);
      masaustuBildir("iPhone'a gönderildi", `${ok} bölüm VLC'de seni bekliyor.`);
    }
    gonderimTur = { ok: 0, telefonda: [], hata: [] };
  }
  oncekiGonderimler = yeni;
}

function yenilemeDegisiklikleri(yeni) {
  const onceSuren = Object.values(yenilemeler).some((y) => y.durum === "bekliyor" || y.durum === "yenileniyor");
  const simdiSuren = Object.values(yeni).some((y) => y.durum === "bekliyor" || y.durum === "yenileniyor");
  if (onceSuren && !simdiSuren) {
    const hatalar = Object.values(yeni).filter((y) => y.durum === "hata");
    const tamam = Object.values(yeni).filter((y) => y.durum === "tamam").length;
    if (tamam) bildirim(`✓ ${tamam} bölümün altyazısı yeni görünüme çevrildi.`);
    if (hatalar.length) bildirim(`${hatalar.length} bölüm güncellenemedi: ${hatalar[0].mesaj}`, { hata: true });
    kutuphaneYukle();
  }
}

let baglantiHatasi = 0;
let sonTamam = -1;
async function durumYenile() {
  let d;
  try {
    d = await api("/api/durum");
  } catch {
    if (++baglantiHatasi >= 3) $("#kapandi").style.display = "grid";
    return;
  }
  baglantiHatasi = 0;
  if (!kapatildi) $("#kapandi").style.display = "none";  // uygulama yeniden açıldıysa kapanış ekranını kaldır
  isler = d.isler;
  sonIs = new Map(isler.map((i) => [i.anahtar, i]));
  isDegisiklikleri(isler);
  gonderimDegisiklikleri(d.gonderimler || {});
  gonderimler = d.gonderimler || {};
  yenilemeDegisiklikleri(d.yenilemeler || {});
  yenilemeler = d.yenilemeler || {};
  listeCiz();
  karoDurumlari();
  kutuphaneDurumlari();
  if (bilgi && !izgaraSecim.suruklemede()) altBilgiGuncelle();
  const tamam = isler.filter((i) => i.durum === "tamam").length;
  if (tamam !== sonTamam) { sonTamam = tamam; kutuphaneYukle(); }  // yeni biten bölüm kütüphaneye
}
setInterval(durumYenile, 800);

$("#klasorBtn").addEventListener("click", () => api("/api/klasor-ac", {}).catch((e) => bildirim(e.message, { hata: true })));

/* ======================================================================== iPhone */
function telefonGoster() {
  const hap = $("#telHap");
  hap.classList.toggle("bagli", telefon === "bagli");
  hap.classList.toggle("sorun", telefon === "sorun");
  const sorun = /şifre/i.test(telefonHata) ? "VLC şifresi gerekli" : "iPhone bulunamadı";
  $("#telYazi").textContent = { bagli: "iPhone bağlı", sorun, kontrol: "iPhone…", yok: "iPhone'u bağla" }[telefon];
  $("#telHap").title = telefon === "sorun" ? telefonHata || "iPhone'daki VLC'ye ulaşılamıyor" : telefon === "bagli" ? "iPhone'daki VLC'ye bağlı" : "iPhone'daki VLC'ye bağlan";
}
function telefonDurumu(durum, hata = "") {
  if (!ayarlar.iphone_adres) return;
  if (telefon === durum && telefonHata === hata) return;
  telefon = durum;
  telefonHata = hata;
  telefonGoster();
}
const gonderimSuruyor = () => Object.values(gonderimler).some((g) => g.durum === "bekliyor" || g.durum === "gonderiliyor");
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && telefon === "sorun" && !gonderimSuruyor()) telefonKontrol();
});
setInterval(() => { if (telefon === "sorun" && document.visibilityState === "visible" && !gonderimSuruyor()) telefonKontrol(); }, 60000);
async function telefonKontrol() {
  if (!ayarlar.iphone_adres) { telefon = "yok"; return telefonGoster(); }
  telefon = "kontrol";
  telefonGoster();
  try { await api("/api/iphone-test", {}); telefon = "bagli"; telefonHata = ""; }
  catch (err) { telefon = "sorun"; telefonHata = err.message; }
  telefonGoster();
}
let telefonHata = "";
function telefonAc() {
  $("#telAdres").value = (ayarlar.iphone_adres || "").replace(/^https?:\/\//, "");
  $("#telSifre").value = ayarlar.iphone_sifre || "";
  $("#telSifreKutu").open = !!ayarlar.iphone_sifre;
  $("#telKaldirBtn").hidden = !ayarlar.iphone_adres;
  const s = $("#telSonuc");
  s.textContent = telefon === "bagli" ? "✓ Bağlı"
    : telefon === "sorun" ? (telefonHata || "Kayıtlı adreste VLC bulunamadı. VLC açık mı, Wi-Fi ile Paylaşım açık mı?") : "";
  s.style.color = telefon === "bagli" ? "var(--ok)" : "var(--uyari)";
  $("#telDlg").showModal();
  if (!ayarlar.iphone_adres) $("#telAdres").focus();
}
$("#telHap").addEventListener("click", telefonAc);
$("#telKapatBtn").addEventListener("click", () => $("#telDlg").close());
$("#telAdres").addEventListener("keydown", (e) => { if (e.key === "Enter") $("#telBaglanBtn").click(); });
$("#telBaglanBtn").addEventListener("click", async () => {
  const adres = $("#telAdres").value.trim();
  const sifre = $("#telSifre").value;
  const s = $("#telSonuc");
  if (!adres) { s.style.color = "var(--hata)"; s.textContent = "VLC'de görünen adresi yaz."; return; }
  const btn = $("#telBaglanBtn");
  btn.disabled = true;
  s.style.color = "var(--soluk)";
  s.textContent = "Bağlanılıyor… (telefon uykudaysa 20 saniye kadar sürebilir)";
  try {
    await api("/api/iphone-test", { adres, sifre });
    await ayarKaydet({ iphone_adres: adres, iphone_sifre: sifre });
    telefon = "bagli";
    telefonHata = "";
    telefonGoster();
    s.style.color = "var(--ok)";
    s.textContent = "✓ Bağlandı. Artık bölümleri tek tıkla gönderebilirsin.";
    $("#telKaldirBtn").hidden = false;
    setTimeout(() => $("#telDlg").open && $("#telDlg").close(), 1400);
  } catch (err) {
    s.style.color = "var(--hata)";
    s.textContent = err.message;
    if (/şifre/i.test(err.message)) $("#telSifreKutu").open = true;
  } finally {
    btn.disabled = false;
  }
});
$("#telKaldirBtn").addEventListener("click", async () => {
  await ayarKaydet({ iphone_adres: "", iphone_sifre: "" });
  telefon = "yok";
  telefonGoster();
  $("#telDlg").close();
});

/* ======================================================================== ayarlar */
function onizlemeGuncelle() {
  $("#onizleme").className = `onizleme ${ayarlar.altyazi_boyut || "normal"}${ayarlar.altyazi_kutu ? " kutu" : ""}${ayarlar.altyazi_kalin ? " kalin" : ""}`;
}
async function stilKaydet(degisen) {
  await ayarKaydet(degisen);
  onizlemeGuncelle();
  kutuphaneYukle();  // hangi bölümlerin eski görünümde olduğu ayara göre değişir
}
async function ayarlariAc() {
  $("#boyutSec").replaceChildren(segment(
    [{ deger: "normal", ad: "Normal" }, { deger: "buyuk", ad: "Büyük" }, { deger: "cok_buyuk", ad: "Çok büyük" }],
    ayarlar.altyazi_boyut || "normal",
    (d) => stilKaydet({ altyazi_boyut: d })));
  $("#kutuSec").replaceChildren(segment(
    [{ deger: "0", ad: "Gölgeli" }, { deger: "1", ad: "Kutulu" }],
    ayarlar.altyazi_kutu ? "1" : "0",
    (d) => stilKaydet({ altyazi_kutu: d === "1" })));
  $("#kalinSec").replaceChildren(segment(
    [{ deger: "0", ad: "Normal" }, { deger: "1", ad: "Kalın" }],
    ayarlar.altyazi_kalin ? "1" : "0",
    (d) => stilKaydet({ altyazi_kalin: d === "1" })));
  $("#eszamanliSec").replaceChildren(segment(
    [1, 2, 3, 4].map((n) => ({ deger: n, ad: String(n) })), ayarlar.eszamanli || 2,
    (n) => ayarKaydet({ eszamanli: n })));
  $("#gorunumAyar").replaceChildren(segment([{ deger: "adli", ad: "Adlarıyla" }, { deger: "kompakt", ad: "Kompakt" }],
    ayarlar.gorunum || "adli", async (g) => { await ayarKaydet({ gorunum: g }); gorunumUygula(); }));
  $("#bildirimSec").replaceChildren(segment([{ deger: "1", ad: "Açık" }, { deger: "0", ad: "Kapalı" }],
    ayarlar.bildirim ? "1" : "0", async (d) => { await ayarKaydet({ bildirim: d === "1" }); bildirimIzniIste(); }));
  $("#ciktiGirdi").value = ayarlar.cikti_klasoru || "indirilenler";
  $("#kullaniciGirdi").value = ayarlar.kullanici_id || "";
  onizlemeGuncelle();
  $("#ayarDlg").showModal();
  try { $("#surum").textContent = `Anindir ${(await api("/api/surum")).surum}`; } catch {}
}
$("#ayarBtn").addEventListener("click", ayarlariAc);
$("#ayarKapatBtn").addEventListener("click", () => $("#ayarDlg").close());
$("#ciktiGirdi").addEventListener("change", async (e) => { await ayarKaydet({ cikti_klasoru: e.target.value }); kutuphaneYukle(); });
$("#kullaniciGirdi").addEventListener("change", async (e) => { await ayarKaydet({ kullanici_id: e.target.value }); $("#ilkIpucu").hidden = !!ayarlar.kullanici_id; });
$("#ciktiAcBtn").addEventListener("click", () => api("/api/klasor-ac", {}).catch((e) => bildirim(e.message, { hata: true })));
$("#gunlukBtn").addEventListener("click", () => api("/api/gunluk-ac", {}).catch((e) => bildirim(e.message, { hata: true })));

/* ======================================================================== kapat */
$("#kapatBtn").addEventListener("click", async () => {
  const aktif = isler.some((i) => ["bekliyor", "indiriliyor", "birlestiriliyor"].includes(i.durum))
    || Object.values(gonderimler).some((g) => g.durum === "bekliyor" || g.durum === "gonderiliyor");
  if (aktif && !(await onayla("Anindir kapatılsın mı?",
    "Devam eden indirme ya da iPhone'a gönderim duracak. Anindir'i tekrar açınca indirmeler kaldığı yerden devam eder.", "Kapat"))) return;
  kapatildi = true;
  await api("/api/kapat", {}).catch(() => {});
  $("#kapandi").style.display = "grid";
});

/* ======================================================================== klavye */
document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  const yazarken = e.target.closest && e.target.closest("input, textarea, select");
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" && !yazarken) {
    e.preventDefault();
    if (aktifSekme() === "indir" && bilgi && !bilgi.film) { secili = new Set(sezonBolumleri().map((b) => b.numara)); secimGuncelle(); }
    if (aktifSekme() === "liste") { kSecili = new Set([...kKarolar.keys()]); kutuphaneDurumlari(); }
  } else if (e.key === "Escape" && !yazarken) {
    if (aktifSekme() === "indir" && secili.size) { secili = new Set(); secimGuncelle(); }
    if (aktifSekme() === "liste" && kSecili.size) { kSecili = new Set(); kutuphaneDurumlari(); }
  } else if (!yazarken && !e.ctrlKey && !e.altKey && !e.metaKey && (e.key === "1" || e.key === "2")) {
    sekmeAc(e.key === "1" ? "indir" : "liste");
  }
});

/* ======================================================================== başlangıç */
(async () => {
  try {
    ayarlar = await api("/api/ayarlar");
    $("#ilkIpucu").hidden = !!ayarlar.kullanici_id;
  } catch {}
  gorunumUygula();
  durumYenile();
  kutuphaneYukle();
  telefonKontrol();
  $("#link").focus();
})();
