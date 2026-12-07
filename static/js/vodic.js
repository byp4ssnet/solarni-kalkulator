// Vodič kroz aplikaciju: sam prolazi kroz stranicu, osvjetljava dijelove, prikazuje tekst
// i čita ga glasom iz pregledača (Web Speech API). Pogodan za snimanje video prezentacije.

const cekaj = (ms) => new Promise((r) => setTimeout(r, ms));
const $ = (s) => document.querySelector(s);
const klikni = (s) => { const e = $(s); if (e) e.click(); };

async function sacekajRezultate() {
  for (let i = 0; i < 60; i++) {
    if (!$("#rezultati").hidden && document.querySelector(".dan")) return;
    await cekaj(250);
  }
}

export const KORACI = [
  { cilj: ".hero", naslov: "Dobrodošli",
    tekst: "Dobrodošli u Solarni kalkulator za Crnu Goru. Za par minuta pokazaću vam kako da saznate koliko struje može da proizvede vaš krov, koliko ćete uštedjeti i za koliko godina se investicija vraća." },
  { cilj: "#mapa", naslov: "1. Lokacija",
    tekst: "Prvi korak je lokacija. Kliknite na mapi tačno na svoju kuću, ili izaberite opštinu sa liste. Aplikacija uzima koordinate te tačke, jer od njih zavisi koliko sunca dobija vaš krov." },
  { cilj: "#scena3d", naslov: "2. Krov u 3D prikazu",
    tekst: "Drugi korak je krov. U trodimenzionalnom prikazu vidite kuću sa panelima. Prikaz možete okretati mišem ili prstom, i približiti ga točkićem." },
  { cilj: ".krov__kontrole", naslov: "Tip i dimenzije krova",
    tekst: "Ovdje birate tip krova: dvovodni, četvorovodni, jednovodni ili ravni, i upisujete dimenzije, nagib i orijentaciju. Paneli se sami raspoređuju po svakoj strani krova, uz slobodan pojas od trideset centimetara uz ivice.",
    akcija: async () => { klikni("label[for=t-cetvorovodni]"); await cekaj(2500); klikni("label[for=t-dvovodni]"); } },
  { cilj: "#tabela-povrsi", naslov: "Strane krova",
    tekst: "U tabeli je svaka strana krova, njena orijentacija i broj panela koji staje. Strane okrenute ka sjeveru aplikacija sama isključuje, jer tamo paneli proizvode znatno manje." },
  { cilj: ".krov__3d", naslov: "Simulacija sunca",
    tekst: "Ispod prikaza je simulacija sunca. Izaberete mjesec i sat, i sunce je tačno tamo gdje je stvarno na vašoj lokaciji, zajedno sa sjenkama. Položaj se računa astronomskim algoritmom američke agencije NOAA.",
    akcija: async () => { const b = $("#sunce-animacija"); if (b && b.textContent.includes("Dan")) b.click(); },
    izlaz: () => { const b = $("#sunce-animacija"); if (b && b.textContent.includes("Stop")) b.click(); } },
  { cilj: "section.korak:nth-of-type(3)", naslov: "3. Potrošnja",
    tekst: "Treći korak je potrošnja. Upišite prosječnu mjesečnu potrošnju sa računa, ili učitajte fajl sa dvanaest mjesečnih očitavanja sa pametnog brojila. Sa računa upišite i udio potrošnje u nižoj tarifi, jer se po zakonu viša i niža tarifa obračunavaju odvojeno. Ako kod kuće punite električni automobil, i to se uračunava." },
  { cilj: "section.korak:nth-of-type(4)", naslov: "4. Opcije i cijene",
    tekst: "U četvrtom koraku birate veličinu sistema, EPCG popust i bateriju. Račun se računa po EPCG tarifnim stavkama, istim kao na vašem računu: aktivna energija, mrežarina, gubici, fiksni dio, naknada za obnovljive izvore i PDV." },
  { cilj: "#dugme", naslov: "Izračun",
    tekst: "Kada je sve spremno, kliknite na dugme Izračunaj.",
    akcija: async () => { klikni("#dugme"); await sacekajRezultate(); } },
  { cilj: ".kpi", naslov: "Glavni rezultati",
    tekst: "Ovo su glavni rezultati: snaga sistema, godišnja proizvodnja, ušteda, povrat investicije, izbjegnuti ugljen-dioksid i neto dobit za dvadeset pet godina." },
  { cilj: ".dva", naslov: "Grafikoni",
    tekst: "Lijevi grafikon poredi proizvodnju i potrošnju po mjesecima. Desni pokazuje novčani tok kroz dvadeset pet godina. Tačka gdje linija prelazi nulu je godina kada se investicija vratila." },
  { cilj: "#tabela-raspored", naslov: "Paneli po stranama krova",
    tekst: "Ovdje je raspored panela po stranama krova, sa prinosom svake strane iz evropske baze PVGIS, koja koristi satelitska mjerenja sunčevog zračenja." },
  { cilj: "#preporuke", naslov: "Ekspertni sistem",
    tekst: "Ekspertni sistem daje preporuke na osnovu pravila ako, onda. Ispod preporuka možete vidjeti kojim redom su se pravila aktivirala." },
  { cilj: "#protekli-kartica", naslov: "Proteklih 30 dana",
    tekst: "Ovaj grafikon pokazuje koliko bi vaš sistem proizveo u proteklih trideset dana po stvarnom vremenu, i koliko je to u odnosu na prosjek." },
  { cilj: "#prognoza", naslov: "Prognoza",
    tekst: "A ovdje je prognoza za naredna tri dana, sa savjetom kada je najbolje uključiti veće potrošače, kao što su veš mašina ili bojler." },
  { cilj: "#rezultati .akcije", naslov: "Scenariji i PDF",
    tekst: "Rezultat možete sačuvati kao scenario i uporediti ga sa drugim varijantama, ili preuzeti cijeli izvještaj kao PDF." },
  { cilj: "#podaci-kartica", naslov: "Aktuelni podaci",
    tekst: "Na kraju, u dijelu aktuelni podaci vidite odakle dolaze svi podaci, za koji period važe i kada su posljednji put provjereni. Aplikacija ih sama ažurira svaka dvadeset četiri sata." },
  { cilj: ".hero", naslov: "Kraj",
    tekst: "To je sve. Hvala što ste pogledali, i neka sunce radi za vas." },
];

// Redoslijed prednosti glasova: ženski prirodni glasovi bliski crnogorskom (ijekavica),
// pa srpski i hrvatski. Koji su dostupni zavisi od pregledača (najviše ih ima Microsoft Edge).
const ZELJENI_GLASOVI = ["Vesna", "Gabrijela", "Sophie", "Dragana", "Lana"];
const ZELJENI_JEZICI = ["bs", "hr", "sr", "sh", "cnr"];

export function dostupniGlasovi() {
  if (!("speechSynthesis" in window)) return [];
  return speechSynthesis.getVoices().filter((v) => ZELJENI_JEZICI.some((j) => v.lang.toLowerCase().startsWith(j)));
}

function najboljiGlas() {
  const glasovi = dostupniGlasovi();
  for (const ime of ZELJENI_GLASOVI) {
    const g = glasovi.find((v) => v.name.includes(ime) && /natural|online|neural/i.test(v.name)) ||
              glasovi.find((v) => v.name.includes(ime));
    if (g) return g;
  }
  return glasovi[0] || null;
}

export class Vodic {
  constructor() {
    this.i = 0;
    this.aktivan = false;
    this.pauza = false;
    this.zvuk = true;
    this.glas = null;
    this.napravi();
  }

  napravi() {
    this.svjetlo = document.createElement("div");
    this.svjetlo.className = "vodic-svjetlo";
    this.panel = document.createElement("div");
    this.panel.className = "vodic-panel";
    this.panel.setAttribute("role", "dialog");
    this.panel.setAttribute("aria-live", "polite");
    this.panel.innerHTML = `
      <div class="vodic-glava"><strong class="vodic-naslov"></strong><span class="vodic-broj"></span></div>
      <p class="vodic-tekst"></p>
      <div class="vodic-traka"><i></i></div>
      <div class="vodic-dugmad">
        <button type="button" data-a="nazad" aria-label="Prethodni korak">◀</button>
        <button type="button" data-a="pauza" aria-label="Pauza">❚❚</button>
        <button type="button" data-a="dalje" aria-label="Sljedeći korak">▶</button>
        <button type="button" data-a="zvuk" aria-label="Uključi ili isključi glas">🔊</button>
        <select class="vodic-glas" aria-label="Izbor glasa"></select>
        <button type="button" data-a="zatvori" aria-label="Zatvori vodič">✕</button>
      </div>`;
    this.panel.addEventListener("click", (e) => {
      const a = e.target.closest("button")?.dataset.a;
      if (a === "nazad") this.idi(this.i - 1);
      if (a === "dalje") this.idi(this.i + 1);
      if (a === "pauza") this.prekidac();
      if (a === "zvuk") { this.zvuk = !this.zvuk; e.target.textContent = this.zvuk ? "🔊" : "🔇"; if (!this.zvuk) this.utisaj(); }
      if (a === "zatvori") this.zatvori();
    });
    this.izborGlasa = this.panel.querySelector(".vodic-glas");
    this.izborGlasa.addEventListener("change", () => {
      this.glas = dostupniGlasovi().find((v) => v.name === this.izborGlasa.value) || null;
    });
    document.body.append(this.svjetlo, this.panel);
    const popuni = () => {
      const glasovi = dostupniGlasovi();
      this.glas = this.glas || najboljiGlas();
      this.izborGlasa.innerHTML = glasovi.length
        ? glasovi.map((v) => `<option value="${v.name}">${v.name.replace(/^Microsoft /, "")}</option>`).join("")
        : '<option value="">(nema glasa za naš jezik)</option>';
      if (this.glas) this.izborGlasa.value = this.glas.name;
    };
    if ("speechSynthesis" in window) { popuni(); speechSynthesis.addEventListener("voiceschanged", popuni); }
    else popuni();
    window.addEventListener("keydown", (e) => {
      if (!this.aktivan) return;
      if (e.key === "Escape") this.zatvori();
      if (e.key === "ArrowRight") this.idi(this.i + 1);
      if (e.key === "ArrowLeft") this.idi(this.i - 1);
      if (e.key === " " && e.target === document.body) { e.preventDefault(); this.prekidac(); }
    });
  }

  pokreni() {
    this.aktivan = true;
    document.body.classList.add("vodic-aktivan");
    this.svjetlo.style.display = "block";
    this.panel.style.display = "block";
    this.prati();
    this.idi(0);
  }

  zatvori() {
    this.aktivan = false;
    this.utisaj();
    this.izlaz();
    document.body.classList.remove("vodic-aktivan");
    this.svjetlo.style.display = "none";
    this.panel.style.display = "none";
  }

  prekidac() {
    this.pauza = !this.pauza;
    this.panel.querySelector('[data-a="pauza"]').textContent = this.pauza ? "▶︎ Nastavi" : "❚❚";
    if (this.pauza) { if ("speechSynthesis" in window) speechSynthesis.pause(); clearTimeout(this.tajmer); }
    else if ("speechSynthesis" in window && speechSynthesis.paused) speechSynthesis.resume();
    else this.zakaziDalje(1500);
  }

  utisaj() {
    clearTimeout(this.tajmer);
    if ("speechSynthesis" in window) speechSynthesis.cancel();
  }

  izlaz() {
    const k = KORACI[this.i];
    if (k && k.izlaz) k.izlaz();
  }

  // osvjetljavanje prati element dok se stranica pomjera
  prati() {
    if (!this.aktivan) return;
    const k = KORACI[this.i];
    const e = k && document.querySelector(k.cilj);
    if (e) {
      const r = e.getBoundingClientRect(), m = 8;
      Object.assign(this.svjetlo.style, {
        top: `${r.top - m}px`, left: `${r.left - m}px`, width: `${r.width + 2 * m}px`, height: `${r.height + 2 * m}px`,
      });
    }
    requestAnimationFrame(() => this.prati());
  }

  async idi(i) {
    if (i < 0 || i >= KORACI.length) { if (i >= KORACI.length) this.zatvori(); return; }
    this.utisaj();
    this.izlaz();
    this.i = i;
    const k = KORACI[i];
    const korak = this.korakId = Symbol();
    this.panel.querySelector(".vodic-naslov").textContent = k.naslov;
    this.panel.querySelector(".vodic-broj").textContent = `${i + 1} / ${KORACI.length}`;
    this.panel.querySelector(".vodic-tekst").textContent = k.tekst;
    this.panel.querySelector(".vodic-traka i").style.width = `${((i + 1) / KORACI.length) * 100}%`;

    const e = document.querySelector(k.cilj);
    if (e) e.scrollIntoView({ behavior: "smooth", block: e.offsetHeight > window.innerHeight * 0.7 ? "start" : "center" });
    await cekaj(900);
    if (korak !== this.korakId) return;
    const akcija = k.akcija ? k.akcija() : null;
    await this.govori(k.tekst, korak);
    if (akcija) await akcija;
    if (korak !== this.korakId || this.pauza) return;
    this.zakaziDalje(900);
  }

  zakaziDalje(ms) {
    clearTimeout(this.tajmer);
    this.tajmer = setTimeout(() => { if (this.aktivan && !this.pauza) this.idi(this.i + 1); }, ms);
  }

  govori(tekst, korak) {
    // bez glasa: vrijeme čitanja procijenjeno po dužini teksta
    if (!this.zvuk || !("speechSynthesis" in window) || !this.glas) {
      return cekaj(Math.max(4000, tekst.length * 65));
    }
    // rečenica po rečenica (neki pregledači prekidaju duge izgovore)
    const recenice = tekst.match(/[^.!?]+[.!?]*/g) || [tekst];
    return new Promise((gotovo) => {
      let n = 0;
      const sljedeca = () => {
        if (korak !== this.korakId || !this.aktivan) return gotovo();
        if (n >= recenice.length) return gotovo();
        const u = new SpeechSynthesisUtterance(recenice[n++].trim());
        u.voice = this.glas;
        u.lang = this.glas.lang;
        u.rate = 0.97;
        u.onend = sljedeca;
        u.onerror = sljedeca;
        speechSynthesis.speak(u);
      };
      sljedeca();
    });
  }
}
