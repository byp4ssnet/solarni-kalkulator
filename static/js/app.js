// Frontend: mapa, 3D krov, slanje forme, rezultati, grafikoni, prognoza, scenariji, PDF, aktuelni podaci.
import { obavijesti, zahtjev } from "./podrska.js";
import { Vodic } from "./vodic.js";
// krov3d.js (three.js sa CDN-a) se učitava posebno, ispod: ako je CDN blokiran ili spor,
// ostatak aplikacije (mapa, forma, izračun) i dalje radi, samo bez 3D prikaza.

const el = (id) => document.getElementById(id);
const forma = el("forma");
let posljednji = null; // posljednji izračun (za scenarije, PDF i provjeru zastarjelosti)
// Glatko pomjeranje stranice samo ako korisnik nije u sistemu isključio animacije
const glatko = () => (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
// Odgovor servera kao JSON; ako Cloudflare/server vrati HTML stranicu greške, poruka je razumljiva
const kaoJson = (odg) => odg.json().catch(() => ({ greska: `Server trenutno nije dostupan (greška ${odg.status}).` }));
// Broj iz polja; prihvata i decimalni zarez, a vrijednost drži u granicama polja
function brojIzPolja(polje, podrazumijevano) {
  const n = Number(String(polje.value).trim().replace(",", "."));
  if (polje.value === "" || !Number.isFinite(n)) return podrazumijevano;
  const min = polje.min !== "" ? Number(polje.min) : -Infinity, max = polje.max !== "" ? Number(polje.max) : Infinity;
  const v = Math.min(max, Math.max(min, n));
  if (v !== n) polje.value = v; // korisnik vidi ispravljenu vrijednost
  return v;
}

// Kad se poslije izračuna promijeni lokacija, krov ili bilo koji unos, prikazani rezultati više ne
// odgovaraju unosu: to se jasno označi dok korisnik ponovo ne klikne "Izračunaj".
function oznaciZastarjeleRezultate(e) {
  if (!posljednji) return;
  // simulacija sunca (mjesec/sat) ne utiče na izračun
  if (e && e.target && e.target.closest && e.target.closest("#sunce-mjesec, #sunce-sat, #sunce-animacija")) return;
  let traka = el("zastarjelo");
  if (!traka) {
    traka = document.createElement("p");
    traka.id = "zastarjelo";
    traka.className = "upozorenje-traka";
    traka.setAttribute("role", "status");
    traka.textContent = "Unos je promijenjen poslije izračuna, pa rezultati ispod važe za prethodni unos. Kliknite „Izračunaj“ za nove rezultate.";
    el("rezultati").prepend(traka);
  }
  traka.hidden = false;
}
forma.addEventListener("input", oznaciZastarjeleRezultate);
forma.addEventListener("change", oznaciZastarjeleRezultate);
const broj = (x, dec = 0) =>
  Number(x).toLocaleString("sr-Latn-ME", { minimumFractionDigits: dec, maximumFractionDigits: dec });
const datum = (d) => (d ? new Date(d).toLocaleString("sr-Latn-ME", { dateStyle: "short", timeStyle: "short" }) : "–");

function nazivPravca(az) {
  const a = ((az % 360) + 540) % 360 - 180; // -180..180
  const imena = [[-157.5, "sjever"], [-112.5, "sjeveroistok"], [-67.5, "istok"], [-22.5, "jugoistok"],
    [22.5, "jug"], [67.5, "jugozapad"], [112.5, "zapad"], [157.5, "sjeverozapad"], [181, "sjever"]];
  return imena.find(([g]) => a < g)[1];
}

// ======================================================================== 1. MAPA
const GRANICE = { lat: [41.8, 43.6], lon: [18.4, 20.4] };
const opstine = [...el("opstina").options].map((o) => {
  const [lat, lon] = o.value.split(",").map(Number);
  return { ime: o.textContent, lat, lon };
});
const najblizaOpstina = (lat, lon) =>
  opstine.reduce((a, b) =>
    (a.lat - lat) ** 2 + ((a.lon - lon) * Math.cos((lat * Math.PI) / 180)) ** 2 <=
    (b.lat - lat) ** 2 + ((b.lon - lon) * Math.cos((lat * Math.PI) / 180)) ** 2 ? a : b);

let konf = null;
let marker = null;
const mapa = window.L ? L.map("mapa", { scrollWheelZoom: false }).setView([42.75, 19.25], 8) : null;
if (mapa) {
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(mapa);
  marker = L.marker([42.4411, 19.2636], { draggable: true }).addTo(mapa);
  marker.on("dragend", () => { const p = marker.getLatLng(); postaviLokaciju(p.lat, p.lng); });
  mapa.on("click", (e) => postaviLokaciju(e.latlng.lat, e.latlng.lng));
  // Granica Crne Gore na mapi (GISCO/Eurostat), da se vidi gdje se može izabrati lokacija
  fetch("/static/geo/crna_gora.geojson").then((o) => o.json()).then((g) => {
    L.geoJSON(g, { interactive: false, style: { color: "#163a52", weight: 2, fill: false, dashArray: "6 4" } }).addTo(mapa);
  }).catch(() => {});
}

// Vraća marker na posljednju ispravnu tačku, da mapa, forma i 3D prikaz ostanu usklađeni
function odbijLokaciju(poruka) {
  prikaziGresku(poruka);
  if (marker) marker.setLatLng([Number(forma.lat.value), Number(forma.lon.value)]);
}

let lokacijaId = 0; // brzi klikovi: važi samo odgovor za posljednji klik
async function postaviLokaciju(lat, lon, pomjeriMapu = false) {
  const id = ++lokacijaId;
  if (lat < GRANICE.lat[0] || lat > GRANICE.lat[1] || lon < GRANICE.lon[0] || lon > GRANICE.lon[1]) {
    return odbijLokaciju("Izabrana tačka je van Crne Gore.");
  }
  // Stvarnu granicu provjerava server (ista provjera kao pri izračunu)
  try {
    const { odg, podaci } = await zahtjev(`/api/lokacija?lat=${lat}&lon=${lon}`);
    if (id !== lokacijaId) return;
    if (!odg.ok) return odbijLokaciju((podaci && podaci.greska) || "Lokacija nije provjerena.");
    if (!podaci.u_crnoj_gori) return odbijLokaciju(podaci.poruka);
  } catch (_) {
    if (id !== lokacijaId) return;
    return odbijLokaciju("Lokacija nije provjerena (nema veze sa serverom).");
  }
  prikaziGresku("");
  forma.lat.value = lat.toFixed(4);
  forma.lon.value = lon.toFixed(4);
  el("prikaz-lat").textContent = broj(lat, 4);
  el("prikaz-lon").textContent = broj(lon, 4);
  const opstina = najblizaOpstina(lat, lon);
  el("prikaz-opstina").textContent = opstina.ime;
  const opcija = [...el("opstina").options].find((o) => o.textContent === opstina.ime);
  if (opcija) el("opstina").value = opcija.value;
  if (marker) marker.setLatLng([lat, lon]);
  if (mapa && pomjeriMapu) mapa.setView([lat, lon], 14);
  // Sunce i razmak redova panela (ravni krov) zavise od geografske širine i dužine
  if (konf) { konf.postavi({ lat, lon }); osvjeziSunce(); }
  oznaciZastarjeleRezultate();
}

el("opstina").addEventListener("change", (e) => {
  const [lat, lon] = e.target.value.split(",").map(Number);
  postaviLokaciju(lat, lon, true);
});

// ======================================================================== 2. 3D KROV
let povrsiKrova = [];

function prikaziPovrsi(povrsi) {
  povrsiKrova = povrsi;
  const tbody = el("tabela-povrsi").tBodies[0];
  tbody.innerHTML = "";
  povrsi.forEach((p) => {
    const tr = document.createElement("tr");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = p.ukljucena;
    cb.setAttribute("aria-label", `Koristi površinu: ${p.naziv}`);
    cb.addEventListener("change", () => konf.ukljuci(p.id, cb.checked));
    const td0 = document.createElement("td");
    td0.append(cb);
    tr.append(td0);
    [p.naziv, `${nazivPravca(p.azimut)} (${p.azimut}°)`, `${p.nagib}°`, broj(p.povrsina_m2, 1), p.max_panela]
      .forEach((v) => { const td = document.createElement("td"); td.textContent = v; tr.append(td); });
    if (!p.ukljucena) tr.classList.add("iskljucena");
    tbody.append(tr);
  });
  const ukl = povrsi.filter((p) => p.ukljucena);
  const max = ukl.reduce((s, p) => s + p.max_panela, 0);
  const wp = Number(el("k-wp").value) || 430;
  el("krov-sazetak").textContent =
    `Na izabrane površine staje najviše ${max} panela (${broj((max * wp) / 1000, 2)} kWp). ` +
    "Raspored uzima u obzir slobodan pojas od 30 cm uz ivice krova.";
  el("povrsi-json").value = JSON.stringify(ukl.map(({ id, naziv, azimut, nagib, max_panela }) => ({ id, naziv, azimut, nagib, max_panela })));
}

function procitajKrov() {
  const tip = forma.tip_krova.value;
  el("nagib-polje").hidden = tip === "ravni";
  el("nosaci-polje").hidden = tip !== "ravni";
  return {
    tip,
    duzina: brojIzPolja(el("k-duzina"), 10),
    sirina: brojIzPolja(el("k-sirina"), 8),
    nagib: Number(el("k-nagib").value),
    nagibNosaca: Number(el("k-nosaci").value),
    azimut: Number(el("k-azimut").value),
  };
}

function prikaziKlizace() {
  el("k-nagib-prikaz").textContent = `${el("k-nagib").value}°`;
  el("k-nosaci-prikaz").textContent = `${el("k-nosaci").value}°`;
  const az = Number(el("k-azimut").value);
  el("k-azimut-prikaz").textContent = `${nazivPravca(az)} (${az}°)`;
}

import("./krov3d.js").then(({ Konfigurator }) => {
  konf = new Konfigurator(el("scena3d"), prikaziPovrsi);
  konf.postavi({ ...procitajKrov(), lat: Number(forma.lat.value) || 42.4411, lon: Number(forma.lon.value) || 19.2636 });
  osvjeziSunce();
}).catch((e) => {
  el("scena3d").innerHTML = '<p class="hint" style="padding:20px">3D prikaz nije dostupan u ovom pregledaču ili mreži. ' +
    "Ostatak kalkulatora radi normalno.</p>";
  obavijesti("3D prikaz krova nije dostupan, pa se površine krova ne mogu birati ručno. " +
    "Probajte noviji pregledač ili drugu mrežu, ili prijavite problem.", { detalji: { greska: String(e) } });
});

function primijeniKrov() {
  if (!konf) return;
  konf.postavi(procitajKrov());
  oznaciZastarjeleRezultate();
}
["k-duzina", "k-sirina"].forEach((id) => el(id).addEventListener("change", primijeniKrov));
["k-nagib", "k-nosaci", "k-azimut"].forEach((id) =>
  el(id).addEventListener("input", () => { prikaziKlizace(); primijeniKrov(); }));
forma.querySelectorAll("input[name=tip_krova]").forEach((r) => r.addEventListener("change", primijeniKrov));
el("k-wp").addEventListener("change", () => prikaziPovrsi(povrsiKrova));
prikaziKlizace();

// ---- sunce
function osvjeziSunce() {
  if (!konf) return;
  const sat = Number(el("sunce-sat").value);
  const sp = konf.postaviVrijeme(Number(el("sunce-mjesec").value), sat);
  const hh = String(Math.floor(sat)).padStart(2, "0"), mm = String(Math.round((sat % 1) * 60)).padStart(2, "0");
  el("sunce-sat-prikaz").textContent = `${hh}:${mm}`;
  el("sunce-info").textContent = sp.visina > 0
    ? `Sunce: ${broj(sp.visina, 1)}° iznad horizonta, azimut ${broj(sp.azimut, 0)}° od sjevera (${nazivPravca(sp.azimut - 180)}). Položaj po NOAA algoritmu.`
    : "Sunce je ispod horizonta.";
}
el("sunce-mjesec").addEventListener("change", osvjeziSunce);
el("sunce-sat").addEventListener("input", osvjeziSunce);
let animacija = null;
el("sunce-animacija").addEventListener("click", (e) => {
  if (animacija) { clearInterval(animacija); animacija = null; e.target.textContent = "▶ Dan"; return; }
  e.target.textContent = "■ Stop";
  animacija = setInterval(() => {
    const s = el("sunce-sat");
    s.value = Number(s.value) >= 21 ? 4 : Number(s.value) + 0.25;
    osvjeziSunce();
  }, 120);
});
osvjeziSunce();

// ======================================================================== 3./4. OPCIJE
// Jednotarifno mjerenje: nema niže tarife. Početne cijene su provjerene samo za dvotarifno mjerenje,
// pa se kod jednotarifnog polja prazne i korisnik upisuje cijene sa svog računa.
function primijeniMjerenje() {
  const jedno = el("mjerenje").value === "jednotarifno";
  document.querySelectorAll(".samo-dvotarifno").forEach((n) => { n.hidden = jedno; });
  document.querySelectorAll("#tarifa-polja input[data-dvotarifno]").forEach((inp) => {
    if (jedno && inp.value === inp.dataset.dvotarifno) inp.value = "";
    if (!jedno && inp.value === "") inp.value = inp.dataset.dvotarifno;
  });
}
el("mjerenje").addEventListener("change", primijeniMjerenje);
primijeniMjerenje();
el("ev").addEventListener("change", (e) => { el("ev-polja").hidden = !e.target.checked; });
el("baterija").addEventListener("change", (e) => { el("baterija-polja").hidden = !e.target.checked; });

// ======================================================================== IZRAČUN
const greska = el("greska");
function prikaziGresku(poruka) {
  greska.textContent = poruka;
  greska.hidden = !poruka;
}

let grafikon = null, grafikonTok = null;

// Polja sa brojem koje pregledač nije mogao pročitati (npr. "0,12" u Firefox-u/Safariju, ili
// slovo): pregledač tada šalje prazno polje, pa bi izračun tiho uzeo početnu vrijednost.
function neispravnoBrojnoPolje() {
  for (const inp of forma.querySelectorAll("input[type=number]")) {
    if (inp.closest("[hidden]")) continue;
    if (inp.validity && inp.validity.badInput) return inp;
  }
  return null;
}

forma.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (el("dugme").disabled) return; // dvostruki klik
  prikaziGresku("");
  const los = neispravnoBrojnoPolje();
  if (los) {
    const naziv = (los.closest("label") ? los.closest("label").textContent : "").replace(/\s+/g, " ").trim();
    prikaziGresku(`Broj u polju „${naziv || "unos"}“ nije ispravan. Upišite samo cifre, a za decimale koristite tačku (npr. 0.12).`);
    los.focus();
    return;
  }
  const dugme = el("dugme");
  dugme.disabled = true;
  dugme.textContent = "Računam…";
  try {
    const krov = procitajKrov(); // krov kakav je bio u trenutku izračuna (za scenarije i PDF)
    // zahtjev(): greške servera i mreže prikazuje kao obavještenje sa prijavom podršci
    const { odg, podaci } = await zahtjev("/api/izracunaj", { method: "POST", body: new FormData(forma) });
    if (!odg.ok) throw new Error((podaci && podaci.greska) || "Greška na serveru.");
    podaci.krov = krov;
    podaci.slikaKrova = null;
    posljednji = podaci;
    prikaziRezultate(podaci);
    if (konf) { try { podaci.slikaKrova = konf.slika(); } catch (_) { /* slika nije obavezna */ } }
    ucitajPrognozu(podaci);
    ucitajProtekle(podaci);
    ucitajStatistiku();
    el("rezultati").scrollIntoView({ behavior: glatko(), block: "start" });
  } catch (err) {
    prikaziGresku(err.message);
  } finally {
    dugme.disabled = false;
    dugme.textContent = "Izračunaj";
  }
});

function postaviTekst(id, t) { el(id).textContent = t; }

function prikaziRezultate({ rezultat: r, preporuke, aktivirana_pravila, izvor_zracenja, ulaz }) {
  el("rezultati").hidden = false;
  if (el("zastarjelo")) el("zastarjelo").hidden = true;
  postaviTekst("k-snaga", `${broj(r.snaga_kwp, 2)} kWp`);
  postaviTekst("k-paneli", `${r.broj_panela} panela × ${r.panel_wp} Wp`);
  postaviTekst("k-proizvodnja", `${broj(r.proizvodnja_godisnja_kwh)} kWh`);
  postaviTekst("k-pokrivenost", `${r.pokrivenost_procenat}% od ${broj(r.potrosnja_godisnja_kwh)} kWh potrošnje`);
  postaviTekst("k-usteda", `${broj(r.usteda_godisnja_eur)} €`);
  postaviTekst("k-racun", r.racun_poslije_eur < 0
    ? `račun ${broj(r.racun_prije_eur)} € → isplata ${broj(-r.racun_poslije_eur)} € godišnje`
    : `račun ${broj(r.racun_prije_eur)} € → ${broj(r.racun_poslije_eur)} € godišnje`);
  postaviTekst("k-povrat", r.povrat_godina != null ? `${broj(r.povrat_godina, 1)} god.` : "> 25 god.");
  postaviTekst("k-investicija", r.investicija_baterija_eur
    ? `investicija ${broj(r.investicija_eur)} € (baterija ${broj(r.investicija_baterija_eur)} €` +
      (r.zamjene_baterije_eur ? ` + zamjena posle ${r.pretpostavke.vijek_baterije_godina} god. ${broj(r.zamjene_baterije_eur)} €` : "") + ")"
    : `investicija ≈ ${broj(r.investicija_eur)} €`);
  postaviTekst("k-co2", `${broj(r.co2_tona_godisnje, 2)} t/god.`);
  postaviTekst("k-co2-vijek", `≈ ${broj(r.co2_tona_vijek, 1)} t za 25 godina`);
  postaviTekst("k-dobit", `${broj(r.neto_dobit_vijek_eur)} €`);
  postaviTekst("k-vijek", `ukupna ušteda ${broj(r.usteda_vijek_eur)} €`);

  nacrtajMjesecni(r);
  nacrtajTok(r);

  const tbody = el("tabela-raspored").tBodies[0];
  tbody.innerHTML = "";
  r.povrsi.forEach((p) => {
    const tr = document.createElement("tr");
    [p.naziv, `${nazivPravca(p.azimut)} (${p.azimut}°)`, `${p.nagib}°`, `${p.broj_panela} / ${p.max_panela}`,
     `${broj(p.snaga_kwp, 2)} kWp`, broj(p.prinos_kwh_po_kwp), `${broj(p.proizvodnja_kwh)} kWh`]
      .forEach((v) => { const td = document.createElement("td"); td.textContent = v; tr.append(td); });
    tbody.append(tr);
  });
  postaviTekst("izvor-podataka",
    `Zračenje: ${izvor_zracenja.join(", ")} za tačku ${broj(ulaz.lat, 4)}, ${broj(ulaz.lon, 4)} (opština ${ulaz.grad}). ` +
    `Potrošnja: ${ulaz.izvor_potrosnje}, u nižoj tarifi ${broj(r.udio_nt_potrosnje * 100, 1)}% (${ulaz.izvor_udjela_nt}). ` +
    `Proizvodnja u nižoj tarifi: ${broj(r.proizvodnja_nt_procenat, 1)}% (nedjelje i rani jutarnji sati, ${ulaz.brojilo}). ` +
    `Cijene: ${ulaz.izvor_cijene}; prosječno ${broj(r.cijena_efektivna_eur_kwh, 4)} €/kWh sa PDV-om i fiksnim dijelom` +
    (r.pretpostavke.popust ? ` (EPCG popust važi ${r.mjeseci_sa_popustom} od 12 mjeseci)` : "") +
    `. Višak 1. aprila: ${broj(r.visak_vt_kwh)} kWh viša + ${broj(r.visak_nt_kwh)} kWh niža tarifa = ${broj(r.isplata_viska_eur)} € isplate` +
    `; rast cijene: ${broj(r.pretpostavke.rast_cijene * 100, 2)}% godišnje (${ulaz.izvor_rasta}).`);

  if (konf) konf.prikaziRaspodjelu(Object.fromEntries(r.povrsi.map((p) => [p.id, p.broj_panela])));

  el("preporuke").innerHTML = "";
  preporuke.forEach((p) => {
    const li = document.createElement("li");
    li.className = p.nivo;
    const b = document.createElement("b");
    b.textContent = p.pravilo;
    li.append(b, document.createTextNode(p.poruka));
    el("preporuke").append(li);
  });
  el("lanac").innerHTML = "";
  aktivirana_pravila.forEach((n) => { const li = document.createElement("li"); li.textContent = n; el("lanac").append(li); });
}

function nacrtajMjesecni(r) {
  if (grafikon) grafikon.destroy();
  grafikon = new Chart(el("grafikon"), {
    data: {
      labels: r.mjeseci,
      datasets: [
        { type: "bar", label: "Proizvodnja (kWh)", data: r.proizvodnja_mjesecno_kwh, backgroundColor: "#f4a524", borderRadius: 6, order: 2 },
        { type: "line", label: "Potrošnja (kWh)", data: r.potrosnja_mjesecno_kwh, borderColor: "#163a52",
          backgroundColor: "#163a52", tension: 0.3, pointRadius: 3, order: 1 },
      ],
    },
    options: {
      maintainAspectRatio: false, animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { position: "bottom", labels: { usePointStyle: true } },
        tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${broj(c.parsed.y)}` } } },
      scales: { y: { beginAtZero: true, grid: { color: "#eee6d6" }, title: { display: true, text: "kWh" } }, x: { grid: { display: false } } },
    },
  });
}

function nacrtajTok(r) {
  if (grafikonTok) grafikonTok.destroy();
  const godine = r.novcani_tok_eur.map((_, i) => i);
  const skupovi = [{
    label: r.baterija_kwh ? "Sa baterijom (€)" : "Kumulativno (€)", data: r.novcani_tok_eur, borderColor: "#2f8f5b",
    tension: 0.2, pointRadius: 0, borderWidth: 2.5,
    fill: { target: { value: 0 }, above: "rgba(47,143,91,.15)", below: "rgba(194,65,45,.12)" },
  }];
  if (r.baterija_kwh) {
    skupovi.push({ label: "Bez baterije (€)", data: r.novcani_tok_bez_baterije_eur, borderColor: "#163a52",
      borderDash: [6, 4], tension: 0.2, pointRadius: 0, borderWidth: 2 });
  }
  grafikonTok = new Chart(el("grafikon-tok"), {
    type: "line",
    data: { labels: godine, datasets: skupovi },
    options: {
      maintainAspectRatio: false, animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { position: "bottom", labels: { usePointStyle: true } },
        tooltip: { callbacks: { title: (c) => `Godina ${c[0].label}`, label: (c) => `${c.dataset.label}: ${broj(c.parsed.y)} €` } } },
      scales: {
        y: { grid: { color: (c) => (c.tick.value === 0 ? "#163a52" : "#eee6d6") }, title: { display: true, text: "€" } },
        x: { title: { display: true, text: "godina" }, grid: { display: false } },
      },
    },
  });
  const pad = broj(r.pretpostavke.degradacija_godisnje * 100, 1);
  const baterijaTekst = r.zamjene_baterije_eur
    ? ` Uračunata je zamjena baterije posle ${r.pretpostavke.vijek_baterije_godina} godina (${broj(r.zamjene_baterije_eur)} €)` +
      (r.ostatak_baterije_eur ? ` i preostala vrijednost posljednje baterije na kraju perioda (${broj(r.ostatak_baterije_eur)} €).` : ".")
    : "";
  postaviTekst("tok-opis", (r.povrat_godina != null
    ? `Linija trajno prelazi nulu nakon ${broj(r.povrat_godina, 1)} godina: tada je investicija vraćena, a sve poslije je čista ušteda. ` +
      `Uračunat je pad proizvodnje panela od ${pad}% godišnje` +
      (r.pretpostavke.rast_cijene
        ? ` i rast cijene struje od ${broj(r.pretpostavke.rast_cijene * 100, 2)}% godišnje.`
        : "; cijena struje je ista svih godina.")
    : `Investicija se ne vraća u toku vijeka trajanja panela (${r.pretpostavke.vijek_godina} godina).`) + baterijaTekst);
}

async function ucitajPrognozu(izracun) {
  const { rezultat, ulaz } = izracun;
  const kutija = el("prognoza"), savjeti = el("savjeti");
  kutija.innerHTML = '<p class="hint">Učitavanje prognoze…</p>';
  savjeti.innerHTML = "";
  try {
    const odg = await fetch("/api/prognoza", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lat: ulaz.lat, lon: ulaz.lon,
        povrsi: rezultat.povrsi.map((p) => ({ azimut: p.azimut, nagib: p.nagib, kwp: p.snaga_kwp })) }),
    });
    const p = await kaoJson(odg);
    if (izracun !== posljednji) return; // u međuvremenu je pokrenut novi izračun
    if (!odg.ok) throw new Error(p.greska);
    const max = Math.max(...p.dani.map((d) => d.proizvodnja_kwh), 1);
    kutija.innerHTML = "";
    p.dani.forEach((d) => {
      const div = document.createElement("div");
      div.className = "dan";
      div.innerHTML = `<div class="dan__naziv"></div><div class="dan__datum"></div>
        <p class="dan__kwh">${broj(d.proizvodnja_kwh, 1)} kWh</p>
        <div class="dan__bar"><i style="width:${(100 * d.proizvodnja_kwh) / max}%"></i></div>
        <div class="dan__meta">☁ oblačnost ${d.oblacnost_procenat ?? "–"}%</div>`;
      div.querySelector(".dan__naziv").textContent = d.dan;
      div.querySelector(".dan__datum").textContent = d.datum.split("-").reverse().join(".");
      kutija.append(div);
    });
    p.savjeti.forEach((s) => { const li = document.createElement("li"); li.textContent = s; savjeti.append(li); });
  } catch (err) {
    if (izracun !== posljednji) return;
    kutija.innerHTML = "";
    const pp = document.createElement("p");
    pp.className = "hint";
    pp.textContent = `Prognoza trenutno nije dostupna. ${err.message || ""}`;
    kutija.append(pp);
  }
}

let grafikonProtekli = null;
async function ucitajProtekle(izracun) {
  const { rezultat, ulaz } = izracun;
  const sazetak = el("protekli-sazetak");
  sazetak.textContent = "Učitavanje…";
  try {
    const odg = await fetch("/api/protekli", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lat: ulaz.lat, lon: ulaz.lon,
        povrsi: rezultat.povrsi.map((p) => ({ azimut: p.azimut, nagib: p.nagib, kwp: p.snaga_kwp })) }),
    });
    const p = await kaoJson(odg);
    if (izracun !== posljednji) return;
    if (!odg.ok) throw new Error(p.greska);
    const razlika = p.procenat_prosjeka - 100;
    const juce = p.juce;
    sazetak.textContent =
      `Juče (${juce.datum.split("-").reverse().join(".")}) bi vaš sistem proizveo oko ${broj(juce.stvarno_kwh, 1)} kWh ` +
      `(prosjek za taj dan: ${broj(juce.prosjek_kwh, 1)} kWh). U proteklih ${p.dani.length} dana: ${broj(p.ukupno_kwh)} kWh, ` +
      (razlika === 0 ? "tačno koliko i prosjek." :
        `što je ${broj(Math.abs(razlika))}% ${razlika > 0 ? "više" : "manje"} od prosjeka (${broj(p.prosjek_kwh)} kWh) – ` +
        `vrijeme je bilo ${razlika > 0 ? "sunčanije" : "oblačnije"} nego obično.`);
    if (grafikonProtekli) grafikonProtekli.destroy();
    grafikonProtekli = new Chart(el("grafikon-protekli"), {
      data: {
        labels: p.dani.map((d) => d.datum.slice(8, 10) + "." + d.datum.slice(5, 7) + "."),
        datasets: [
          { type: "bar", label: "Stvarno vrijeme (kWh)", data: p.dani.map((d) => d.stvarno_kwh), backgroundColor: "#f4a524", borderRadius: 4, order: 2 },
          { type: "line", label: "Prosjek (kWh)", data: p.dani.map((d) => d.prosjek_kwh), borderColor: "#163a52",
            pointRadius: 0, borderWidth: 2, borderDash: [5, 4], order: 1 },
        ],
      },
      options: {
        maintainAspectRatio: false, animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { position: "bottom", labels: { usePointStyle: true } },
          tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${broj(c.parsed.y, 1)}` } } },
        scales: { y: { beginAtZero: true, grid: { color: "#eee6d6" }, title: { display: true, text: "kWh" } },
          x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 10 } } },
      },
    });
  } catch (err) {
    if (izracun !== posljednji) return;
    sazetak.textContent = `Podaci za protekle dane trenutno nisu dostupni. ${err.message || ""}`;
  }
}

// ======================================================================== SCENARIJI
const KLJUC = "solarni-scenariji";
let scenariji = [];
try { scenariji = JSON.parse(localStorage.getItem(KLJUC) || "[]"); } catch (_) { scenariji = []; }
const sacuvajScenarije = () => { try { localStorage.setItem(KLJUC, JSON.stringify(scenariji)); } catch (_) {} };

const REDOVI = [
  ["Krov", (s) => s.krov],
  ["Lokacija", (s) => s.lokacija],
  ["Snaga", (s) => `${broj(s.snaga, 2)} kWp (${s.paneli} panela)`],
  ["Proizvodnja", (s) => `${broj(s.proizvodnja)} kWh`],
  ["Potrošnja", (s) => `${broj(s.potrosnja)} kWh`],
  ["Investicija", (s) => `${broj(s.investicija)} €`],
  ["Ušteda godišnje", (s) => `${broj(s.usteda)} €`],
  ["Povrat", (s) => (s.povrat != null ? `${broj(s.povrat, 1)} god.` : "> 25 god.")],
  ["Neto dobit 25 god.", (s) => `${broj(s.dobit)} €`],
  ["CO₂ godišnje", (s) => `${broj(s.co2, 2)} t`],
];

function prikaziScenarije() {
  const kartica = el("scenariji"), t = el("tabela-scenarija");
  kartica.hidden = scenariji.length === 0;
  t.innerHTML = "";
  if (!scenariji.length) return;
  const najbolji = Math.max(...scenariji.map((s) => s.dobit));
  const zag = document.createElement("tr");
  zag.append(document.createElement("th"));
  scenariji.forEach((s, i) => {
    const th = document.createElement("th");
    th.textContent = `Scenario ${i + 1}${s.dobit === najbolji && scenariji.length > 1 ? " ★" : ""} `;
    const x = document.createElement("button");
    x.type = "button"; x.className = "link"; x.textContent = "ukloni";
    x.addEventListener("click", () => { scenariji.splice(i, 1); sacuvajScenarije(); prikaziScenarije(); });
    th.append(x);
    zag.append(th);
  });
  const thead = document.createElement("thead");
  thead.append(zag);
  const tbody = document.createElement("tbody");
  REDOVI.forEach(([naziv, f]) => {
    const tr = document.createElement("tr");
    const th = document.createElement("th");
    th.textContent = naziv;
    tr.append(th);
    scenariji.forEach((s) => { const td = document.createElement("td"); td.textContent = f(s); tr.append(td); });
    tbody.append(tr);
  });
  t.append(thead, tbody);
}

el("sacuvaj-scenario").addEventListener("click", () => {
  if (!posljednji) return;
  // krov iz trenutka izračuna, da opis odgovara brojevima (i kad je unos poslije promijenjen)
  const r = posljednji.rezultat, k = posljednji.krov || procitajKrov();
  const tipovi = { dvovodni: "Dvovodni", cetvorovodni: "Četvorovodni", jednovodni: "Jednovodni", ravni: "Ravni" };
  const s = {
    krov: `${tipovi[k.tip]}, ${k.duzina}×${k.sirina} m, ${k.tip === "ravni" ? k.nagibNosaca : k.nagib}°, ${nazivPravca(k.azimut)}` +
      (r.baterija_kwh ? `, baterija ${r.baterija_kwh} kWh` : ""),
    lokacija: posljednji.ulaz.grad, snaga: r.snaga_kwp, paneli: r.broj_panela,
    proizvodnja: r.proizvodnja_godisnja_kwh, potrosnja: r.potrosnja_godisnja_kwh, investicija: r.investicija_eur,
    usteda: r.usteda_godisnja_eur, povrat: r.povrat_godina, dobit: r.neto_dobit_vijek_eur, co2: r.co2_tona_godisnje,
  };
  scenariji.push(s);
  if (scenariji.length > 4) scenariji.shift();
  sacuvajScenarije();
  prikaziScenarije();
  el("scenariji").scrollIntoView({ behavior: glatko(), block: "nearest" });
});
el("obrisi-scenarije").addEventListener("click", () => { scenariji = []; sacuvajScenarije(); prikaziScenarije(); });
prikaziScenarije();

// ======================================================================== PDF IZVJEŠTAJ
// Grafikoni (Chart.js) se prije i poslije štampe prilagode veličini papira, odnosno ekrana
const promijeniVelicinuGrafikona = () => {
  if (window.Chart && Chart.instances) Object.values(Chart.instances).forEach((c) => c.resize());
};
window.addEventListener("beforeprint", promijeniVelicinuGrafikona);
window.addEventListener("afterprint", promijeniVelicinuGrafikona);

el("pdf").addEventListener("click", () => {
  if (!posljednji) return;
  const u = posljednji.ulaz, k = posljednji.krov || procitajKrov();
  el("print-datum").textContent = `Izrađeno: ${new Date().toLocaleString("sr-Latn-ME")} · Solarni kalkulator za Crnu Goru`;
  el("print-ulaz").textContent =
    `Lokacija: ${broj(u.lat, 4)}, ${broj(u.lon, 4)} (opština ${u.grad}). Krov: ${k.tip}, ${k.duzina} × ${k.sirina} m, ` +
    `nagib ${k.tip === "ravni" ? k.nagibNosaca : k.nagib}°, prednja strana: ${nazivPravca(k.azimut)}.`;
  // objašnjenja (zatvoreni <details>) se inače ne odštampaju
  document.querySelectorAll("#rezultati details").forEach((d) => { d.open = true; });
  const slika = el("print-krov");
  const src = posljednji.slikaKrova || (konf ? konf.slika() : "");
  // štampa tek kad je slika krova učitana (inače na iPhone-u ostane prazno mjesto)
  if (src && slika.getAttribute("src") !== src) {
    let gotovo = false;
    const stampaj = () => { if (!gotovo) { gotovo = true; window.print(); } };
    slika.onload = stampaj;
    slika.onerror = stampaj;
    slika.src = src;
    setTimeout(stampaj, 1500);
  } else {
    window.print();
  }
});

// ======================================================================== AKTUELNI PODACI I STATISTIKA
function prikaziPodatke(p) {
  const tbody = document.querySelector("#tabela-podaci tbody");
  const redovi = [
    ["Cijena struje, tipično domaćinstvo", `${broj(p.cijena_struje.cijena, 4)} €/kWh`, p.cijena_struje.period || "–",
      p.cijena_struje.izvor, datum(p.cijena_struje.datum), "2× godišnje"],
    ...(p.cijene_po_razredima || []).map((r) =>
      [`  · razred ${r.opis}`, `${broj(r.cijena, 4)} €/kWh`, r.period, "Eurostat (nrg_pc_204)", datum(r.datum), "2× godišnje"]),
    ...(p.rast_cijene ? [["Rast cijene struje (prosjek)", `${broj(p.rast_cijene.vrijednost * 100, 2)}% godišnje`,
      p.rast_cijene.period || "–", p.rast_cijene.izvor, datum(p.rast_cijene.datum), "2× godišnje"]] : []),
    ["Emisioni faktor mreže CG", `${broj(p.co2_faktor.vrijednost, 3)} kg CO₂/kWh`, p.co2_faktor.period || "–",
      p.co2_faktor.izvor, datum(p.co2_faktor.datum), "1× godišnje"],
    ["Prognoza zračenja", "naredna 3 dana", "danas", "Open-Meteo", "pri svakom izračunu", "svakog sata"],
    ["Sunčevo zračenje (prosjek)", "po tački i površini krova", "višegodišnji prosjek", "PVGIS (EU JRC)",
      "čuva se 90 dana", "rijetko (nove verzije baze)"],
  ];
  tbody.innerHTML = "";
  redovi.forEach((r) => {
    const tr = document.createElement("tr");
    r.forEach((v) => { const td = document.createElement("td"); td.textContent = v; tr.append(td); });
    tbody.append(tr);
  });
  const ul = el("dnevnik");
  ul.innerHTML = "";
  p.dnevnik.forEach((d) => {
    const li = document.createElement("li");
    const s = document.createElement("span");
    const vrsta = d.uspjeh === 2 ? ["info", "ℹ "] : d.uspjeh ? ["ok", "✓ "] : ["ne", "✗ "];
    s.className = vrsta[0];
    s.textContent = vrsta[1];
    li.append(s, document.createTextNode(`${datum(d.datum)} · ${d.izvor}: ${d.poruka || ""}`));
    ul.append(li);
  });
  if (p.istorija_cijene.length > 1) {
    const li = document.createElement("li");
    li.textContent = "Istorija cijene: " + p.istorija_cijene.map((h) => `${h.period}: ${broj(h.vrijednost, 4)} €/kWh`).join(" · ");
    ul.append(li);
  }
}

async function ucitajPodatke() {
  try {
    const { odg, podaci } = await zahtjev("/api/podaci");
    if (odg.ok) prikaziPodatke(podaci);
  } catch (_) { /* obavještenje je već prikazano */ }
}

el("azuriraj").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  btn.textContent = "Ažuriram…";
  try {
    const { odg, podaci: p } = await zahtjev("/api/azuriraj", { method: "POST" });
    if (odg.status === 429) {
      obavijesti((p && p.greska) || "Podaci su nedavno ažurirani. Pokušajte kasnije.", { greska: false, trajanje: 6000 });
      return;
    }
    if (!odg.ok) return;
    prikaziPodatke(p);
    forma.co2_faktor.value = p.co2_faktor.vrijednost;
  } catch (_) {
    /* obavještenje je već prikazano */
  } finally {
    btn.disabled = false;
    btn.textContent = "Ažuriraj sada";
  }
});

async function ucitajStatistiku() {
  try {
    const { odg, podaci: redovi } = await zahtjev("/api/statistika");
    const tbody = document.querySelector("#statistika tbody");
    if (!odg.ok || !redovi.length) return;
    tbody.innerHTML = "";
    redovi.forEach((r) => {
      const tr = document.createElement("tr");
      [r.grad, r.broj_izracuna, broj(r.prosjecna_snaga_kwp, 1), broj(r.prinos_kwh_po_kwp),
        r.prosjecan_povrat_god != null ? broj(r.prosjecan_povrat_god, 1) : "–", r.bez_povrata ?? 0,
        broj(r.ukupno_co2_tona, 2)]
        .forEach((v) => { const td = document.createElement("td"); td.textContent = v; tr.append(td); });
      tbody.append(tr);
    });
  } catch (_) {}
}

ucitajPodatke();
setTimeout(ucitajPodatke, 8000);
ucitajStatistiku();

// ======================================================================== VODIČ
let vodic = null;
const pokreniVodic = () => { vodic = vodic || new Vodic(); vodic.pokreni(); };
el("pokreni-vodic").addEventListener("click", pokreniVodic);
// Sa linka (?vodic=1) vodič se samo otvori i čeka dodir: telefoni (iPhone) ne puštaju zvuk bez dodira.
if (new URLSearchParams(location.search).has("vodic")) {
  setTimeout(() => { vodic = vodic || new Vodic(); vodic.ponudi(); }, 1000);
}

window.__aplikacijaRadi = true; // za provjeru u index.html (stari pregledači)
