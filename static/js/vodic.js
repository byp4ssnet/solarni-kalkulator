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

// Tekstovi su pisani za svakoga, i za one koji se ne razumiju u struju i solarne panele.
// Glas: audio fajlovi u static/audio/vodic/ (prirodni ženski glas), napravljeni skriptom
// alati/generisi_glas_vodica.py. Kad se tekst ovdje promijeni, skriptu treba pokrenuti ponovo;
// dok se to ne uradi, za taj korak čita glas pregledača.
export const KORACI = [
  { cilj: ".hero", naslov: "Dobrodošli",
    tekst: "Dobrodošli! Ovaj kalkulator vam pomaže da saznate da li se isplati staviti solarne panele na krov vaše kuće. Ne morate ništa znati o struji ni o panelima. Za par minuta ću vas provesti kroz sve, korak po korak. Vodič možete zaustaviti u svakom trenutku, ili ga zatvoriti na iksić." },
  { cilj: "#mapa", naslov: "1. Gdje je vaša kuća",
    tekst: "Prvo nam recite gdje je vaša kuća. Kliknite na mapi tačno na svoju kuću, ili samo izaberite svoju opštinu sa liste. Ovo je važno, jer na primjer u Baru ima više sunca nego na Žabljaku, pa isti paneli ne daju svuda istu količinu struje." },
  { cilj: "#scena3d", naslov: "2. Vaš krov",
    tekst: "Ovdje vidite kuću sa panelima na krovu. Sliku možete okretati mišem, ili prstom na telefonu, da je pogledate sa svih strana. Točkićem na mišu je približavate i udaljavate." },
  { cilj: ".krov__kontrole", naslov: "Oblik i veličina krova",
    tekst: "Sada izaberite kakav vam je krov, na primjer na dvije vode, na četiri vode ili ravan. Zatim upišite dužinu i širinu kuće u metrima. Ako ne znate tačno, slobodno upišite otprilike. Klizačima podešavate koliko je krov strm i na koju stranu svijeta gleda. Kalkulator sam rasporedi panele po krovu.",
    akcija: async () => { klikni("label[for=t-cetvorovodni]"); await cekaj(2500); klikni("label[for=t-dvovodni]"); } },
  { cilj: "#tabela-povrsi", naslov: "Strane krova",
    tekst: "U ovoj tabeli je svaka strana krova i koliko panela na nju staje. Strana koja gleda na sjever dobija malo sunca, pa je kalkulator sam preskače. Najbolje su strane koje gledaju na jug." },
  { cilj: ".krov__3d", naslov: "Sunce i sjenke",
    tekst: "Ispod slike možete vidjeti kako sunce prelazi preko vašeg krova. Izaberite mjesec i sat, i vidjećete gdje je sunce u tom trenutku i gdje padaju sjenke. Tako lako vidite da li nešto zaklanja panele.",
    akcija: async () => { const b = $("#sunce-animacija"); if (b && b.textContent.includes("Dan")) b.click(); },
    izlaz: () => { const b = $("#sunce-animacija"); if (b && b.textContent.includes("Stop")) b.click(); } },
  { cilj: "section.korak:nth-of-type(3)", naslov: "3. Koliko struje trošite",
    tekst: "Sada nam treba vaš račun za struju. Na njemu piše koliko kilovat-sati potrošite mjesečno. Upišite taj broj. Ako imate dvotarifno brojilo, sa računa prepišite i koliki dio struje trošite noću, u jeftinijoj tarifi. Ako to ne znate, ostavite prazno, pa se uzima prosjek za Crnu Goru. Ako kod kuće punite električni automobil, označite i to." },
  { cilj: "section.korak:nth-of-type(4)", naslov: "4. Veličina i cijena",
    tekst: "Ovdje birate koliko veliki sistem želite i da li vam treba baterija. Baterija čuva struju koju paneli proizvedu danju, pa je možete koristiti uveče. Ako niste sigurni, ostavite kako jeste, jer su već upisane uobičajene vrijednosti. Cijene struje su iste kao na vašem računu od Elektroprivrede." },
  { cilj: "#dugme", naslov: "Izračunaj",
    tekst: "Kada ste sve upisali, kliknite na dugme Izračunaj. Proračun traje nekoliko sekundi.",
    akcija: async () => { klikni("#dugme"); await sacekajRezultate(); } },
  { cilj: ".kpi", naslov: "Najvažnije brojke",
    tekst: "Evo rezultata. Ovdje vidite koliko struje bi paneli proizveli za godinu dana, koliko biste novca uštedjeli godišnje, i za koliko godina vam se vrati novac uložen u panele. Poslije toga, sve što uštedite je čista zarada. Vidite i koliko manje zagađujete vazduh." },
  { cilj: ".dva", naslov: "Grafikoni",
    tekst: "Lijevi grafikon pokazuje koliko struje paneli proizvode, a koliko vi trošite, za svaki mjesec. Ljeti proizvode više, a zimi manje. Desni grafikon pokazuje vaš novac kroz dvadeset pet godina. Na početku je ispod nule, jer ste platili panele. Godina u kojoj linija pređe nulu je godina kada vam se novac vratio." },
  { cilj: "#tabela-raspored", naslov: "Paneli po stranama krova",
    tekst: "Ovdje piše koliko panela ide na svaku stranu krova i koliko struje daje svaka strana. Podaci o suncu dolaze iz evropske baze, koja se zasniva na mjerenjima sa satelita." },
  { cilj: "#preporuke", naslov: "Savjeti za vas",
    tekst: "Ovdje kalkulator daje savjete baš za vaš slučaj, na primjer da li vam se isplati baterija, ili da li je sistem prevelik za vašu potrošnju." },
  { cilj: "#protekli-kartica", naslov: "Proteklih 30 dana",
    tekst: "Ovaj grafikon pokazuje koliko bi vaši paneli proizveli u proteklih mjesec dana, po pravom vremenu koje je bilo. Tako vidite kako oblačni dani utiču na proizvodnju." },
  { cilj: "#prognoza", naslov: "Prognoza",
    tekst: "A ovdje je prognoza za naredne dane. Kalkulator vam savjetuje kada je najbolje uključiti veš mašinu, bojler ili druge velike potrošače, da biste koristili svoju struju sa krova." },
  { cilj: "#rezultati .akcije", naslov: "Sačuvajte i uporedite",
    tekst: "Rezultat možete sačuvati, pa promijeniti nešto, na primjer dodati bateriju, i uporediti obje varijante. Cijeli izvještaj možete preuzeti kao PDF dokument, odštampati ga ili poslati majstoru." },
  { cilj: "#podaci-kartica", naslov: "Odakle su podaci",
    tekst: "Na kraju, ovdje piše odakle su sve cijene i podaci, i kada su posljednji put provjereni. Kalkulator ih sam osvježava svakog dana, pa ne morate brinuti da su zastarjeli." },
  { cilj: ".hero", naslov: "Kraj",
    tekst: "To je sve! Ako vam nešto nije jasno, dolje na stranici je dugme za podršku, pa nam slobodno pišite. Hvala što ste pogledali, i neka sunce radi za vas." },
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

// Unaprijed snimljeni prirodni glas (deploy/generisi_glas_vodica.py)
const PRIRODNI = "__prirodni__";
const AUDIO_FASCIKLA = new URL("../audio/vodic/", import.meta.url);

export class Vodic {
  constructor() {
    this.i = 0;
    this.aktivan = false;
    this.pauza = false;
    this.zvuk = true;
    this.glas = null;          // glas pregledača (rezerva)
    this.izbor = PRIRODNI;     // šta je izabrano u listi glasova
    this.snimci = null;        // manifest.json: [{fajl, tekst}]
    this.audio = new Audio();
    this.audio.preload = "auto";
    this.zavrsiAudio = null;
    this.napravi();
    fetch(new URL("manifest.json", AUDIO_FASCIKLA))
      .then((o) => (o.ok ? o.json() : null))
      .then((m) => { this.snimci = (m && m.koraci) || null; this.popuniGlasove(); })
      .catch(() => { this.snimci = null; this.popuniGlasove(); });
  }

  // snimak za korak i, samo ako je napravljen baš za ovaj tekst
  snimak(i, tekst) {
    const s = this.snimci && this.snimci[i];
    return s && s.tekst === tekst ? new URL(s.fajl + (s.v ? `?v=${s.v}` : ""), AUDIO_FASCIKLA).href : null;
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
      this.izbor = this.izborGlasa.value;
      if (this.izbor !== PRIRODNI) this.glas = dostupniGlasovi().find((v) => v.name === this.izbor) || null;
    });
    document.body.append(this.svjetlo, this.panel);
    if ("speechSynthesis" in window) {
      this.popuniGlasove();
      speechSynthesis.addEventListener("voiceschanged", () => this.popuniGlasove());
    } else this.popuniGlasove();
    window.addEventListener("keydown", (e) => {
      if (!this.aktivan) return;
      if (e.key === "Escape") this.zatvori();
      if (e.key === "ArrowRight") this.idi(this.i + 1);
      if (e.key === "ArrowLeft") this.idi(this.i - 1);
      if (e.key === " " && e.target === document.body) { e.preventDefault(); this.prekidac(); }
    });
  }

  popuniGlasove() {
    const glasovi = dostupniGlasovi();
    this.glas = this.glas || najboljiGlas();
    const opcije = [];
    if (this.snimci) opcije.push(`<option value="${PRIRODNI}">Prirodni glas (preporučeno)</option>`);
    glasovi.forEach((v) => {
      const ime = v.name.replace(/^Microsoft /, "").replace(/[<>&"]/g, "");
      opcije.push(`<option value="${v.name.replace(/"/g, "&quot;")}">${ime}</option>`);
    });
    this.izborGlasa.innerHTML = opcije.join("") || '<option value="">(nema glasa za naš jezik)</option>';
    if (this.izbor === PRIRODNI && !this.snimci && this.glas) this.izbor = this.glas.name;
    if (this.izbor !== PRIRODNI && this.snimci && !glasovi.some((v) => v.name === this.izbor)) this.izbor = PRIRODNI;
    this.izborGlasa.value = this.izbor;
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
    if (this.pauza) {
      clearTimeout(this.tajmer);
      if (this.zavrsiAudio) this.audio.pause();
      else if ("speechSynthesis" in window) speechSynthesis.pause();
    } else if (this.zavrsiAudio) this.audio.play().catch(() => this.zavrsiAudio && this.zavrsiAudio());
    else if ("speechSynthesis" in window && speechSynthesis.paused) speechSynthesis.resume();
    else this.zakaziDalje(1500);
  }

  utisaj() {
    clearTimeout(this.tajmer);
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    this.audio.pause();
    if (this.zavrsiAudio) this.zavrsiAudio();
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
    await this.govori(k.tekst, korak, i);
    if (akcija) await akcija;
    if (korak !== this.korakId || this.pauza) return;
    this.zakaziDalje(900);
  }

  zakaziDalje(ms) {
    clearTimeout(this.tajmer);
    this.tajmer = setTimeout(() => { if (this.aktivan && !this.pauza) this.idi(this.i + 1); }, ms);
  }

  async govori(tekst, korak, i) {
    const src = this.zvuk && this.izbor === PRIRODNI ? this.snimak(i, tekst) : null;
    if (src) {
      const uspjeh = await this.pustiSnimak(src, korak);
      if (uspjeh || korak !== this.korakId || !this.aktivan) return;
      // snimak se nije mogao pustiti (npr. pregledač blokira zvuk): rezerva je glas pregledača
    }
    return this.govoriPregledac(tekst, korak);
  }

  // true = snimak odsviran (ili prekinut prelaskom na drugi korak), false = nije se mogao pustiti
  pustiSnimak(src, korak) {
    return new Promise((gotovo) => {
      let zavrseno = false;
      const kraj = (uspjeh) => {
        if (zavrseno) return;
        zavrseno = true;
        this.audio.onended = this.audio.onerror = null;
        if (this.zavrsiAudio === zavrsi) this.zavrsiAudio = null;
        gotovo(uspjeh);
      };
      const zavrsi = () => kraj(true);
      this.zavrsiAudio = zavrsi;
      this.audio.onended = () => kraj(true);
      this.audio.onerror = () => kraj(false);
      this.audio.src = src;
      this.audio.currentTime = 0;
      this.audio.play().catch(() => kraj(korak !== this.korakId));
    });
  }

  govoriPregledac(tekst, korak) {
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
