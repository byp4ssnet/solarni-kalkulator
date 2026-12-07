// Obavještenja o greškama i prijava problema podršci.
// Svaka neočekivana greška (server, mreža, JavaScript) prikaže obavještenje sa dugmetom
// "Prijavi problem", koje otvara formu i šalje prijavu na /api/podrska.

let posljednjaGreska = null;

function element(tag, svojstva = {}, ...djeca) {
  const n = Object.assign(document.createElement(tag), svojstva);
  djeca.forEach((d) => n.append(d));
  return n;
}

function kontejner() {
  let k = document.getElementById("obavjestenja");
  if (!k) {
    k = element("div", { id: "obavjestenja", className: "obavjestenja" });
    k.setAttribute("aria-live", "assertive");
    document.body.append(k);
  }
  return k;
}

// Prikazuje obavještenje. Za greške nudi prijavu podršci sa tehničkim detaljima.
export function obavijesti(poruka, { greska = true, detalji = null, trajanje = 0 } = {}) {
  if (greska) posljednjaGreska = { poruka, detalji, vrijeme: new Date().toISOString() };
  const zatvori = element("button", { type: "button", className: "obavjestenje__x", textContent: "×" });
  zatvori.setAttribute("aria-label", "Zatvori obavještenje");
  const kutija = element("div", { className: `obavjestenje ${greska ? "obavjestenje--greska" : ""}` },
    element("p", { textContent: poruka }));
  kutija.setAttribute("role", greska ? "alert" : "status");
  if (greska) {
    const prijavi = element("button", { type: "button", className: "btn btn--mali", textContent: "Prijavi problem podršci" });
    prijavi.addEventListener("click", () => { kutija.remove(); otvoriPrijavu("greska"); });
    kutija.append(prijavi);
  }
  kutija.append(zatvori);
  zatvori.addEventListener("click", () => kutija.remove());
  kontejner().append(kutija);
  if (trajanje) setTimeout(() => kutija.remove(), trajanje);
}

// Forma za prijavu (i za obično pitanje, preko linka "Podrška" u podnožju)
export function otvoriPrijavu(vrsta = "pitanje") {
  const dijalog = element("dialog", { className: "prijava" });
  const opis = element("textarea", { name: "opis", rows: 5, maxLength: 2000, required: true,
    placeholder: vrsta === "greska" ? "Šta ste radili kad se greška pojavila?" : "Vaše pitanje ili problem" });
  const kontakt = element("input", { type: "email", name: "kontakt", maxLength: 120, placeholder: "ime@primjer.com" });
  const saglasnost = element("input", { type: "checkbox", name: "saglasnost", checked: vrsta === "greska" });
  const poruka = element("p", { className: "greska", hidden: true });
  const posalji = element("button", { type: "submit", className: "btn", textContent: "Pošalji" });
  const odustani = element("button", { type: "button", className: "link", textContent: "Odustani" });
  const forma = element("form", { method: "dialog" },
    element("h3", { textContent: vrsta === "greska" ? "Prijava problema" : "Podrška" }),
    element("p", { className: "hint", hidden: document.body.dataset.javnePrijave !== "1",
      textContent: "Opis prijave se objavljuje javno na GitHub-u (otvoreni kod), da bi problem mogao riješiti " +
        "bilo ko. Ne upisujte lične podatke. Email ispod vidi samo podrška." }),
    element("label", { textContent: "Opis" }, opis),
    element("label", { textContent: "Email za odgovor (neobavezno)" }, kontakt),
    element("label", { className: "check" }, saglasnost,
      document.createTextNode(" Pošalji tehničke detalje (poruka greške, stranica, pregledač) – bez podataka iz forme")),
    poruka,
    element("div", { className: "prijava__dugmad" }, posalji, odustani));
  dijalog.append(forma);
  document.body.append(dijalog);
  // iOS prije 15.4 nema <dialog> (showModal/close): tada se prozor prikaže kao običan element
  const imaDijalog = typeof dijalog.showModal === "function";
  const zatvori = () => { if (imaDijalog && dijalog.open) dijalog.close(); dijalog.remove(); };
  dijalog.addEventListener("close", () => dijalog.remove()); // i kad se zatvori tipkom Esc
  odustani.addEventListener("click", zatvori);
  forma.addEventListener("submit", async (e) => {
    e.preventDefault();
    poruka.hidden = true;
    posalji.disabled = true;
    try {
      const odg = await fetch("/api/podrska", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          vrsta, opis: opis.value, kontakt: kontakt.value, saglasnost_detalji: saglasnost.checked,
          detalji: { greska: posljednjaGreska, stranica: location.pathname, pregledac: navigator.userAgent },
        }),
      });
      const p = await odg.json().catch(() => ({ greska: `Server trenutno nije dostupan (greška ${odg.status}).` }));
      if (!odg.ok) throw new Error(p.greska || "Slanje nije uspjelo.");
      zatvori();
      obavijesti(p.poruka || "Hvala, prijava je poslata.", { greska: false, trajanje: 6000 });
    } catch (err) {
      poruka.textContent = `${err.message} Ako problem ostane, pokušajte kasnije.`;
      poruka.hidden = false;
    } finally {
      posalji.disabled = false;
    }
  });
  if (imaDijalog) dijalog.showModal();
  else { dijalog.setAttribute("open", ""); dijalog.classList.add("prijava--bez-modala"); }
  opis.focus();
}

// Fetch koji svaku grešku servera ili mreže pretvara u obavještenje sa prijavom.
// Greške unosa (400) vraća pozivaocu, jer se prikazuju pored forme.
export async function zahtjev(url, opcije) {
  let odg;
  try {
    odg = await fetch(url, opcije);
  } catch (err) {
    obavijesti("Nema veze sa serverom. Provjerite internet vezu i pokušajte ponovo.", { detalji: { url, greska: String(err) } });
    throw err;
  }
  let podaci = null;
  try { podaci = await odg.json(); } catch (_) { /* odgovor nije JSON */ }
  if (odg.status >= 500 && !(podaci && podaci.greska && odg.status === 503)) {
    obavijesti((podaci && podaci.greska) || "Došlo je do greške na serveru.", { detalji: { url, status: odg.status } });
  }
  return { odg, podaci };
}

// Greške koje nisu iz aplikacije (dodaci pregledača, tuđe skripte, bezopasno upozorenje
// "ResizeObserver loop" iz grafikona) ne smiju plašiti korisnika obavještenjem o grešci.
const tudjaGreska = (e) =>
  !e.filename || /ResizeObserver loop|^Script error/i.test(e.message || "") ||
  !e.filename.startsWith(location.origin);

window.addEventListener("error", (e) => {
  if (tudjaGreska(e)) return;
  obavijesti("Došlo je do greške u aplikaciji. Osvježite stranicu; ako se ponovi, prijavite problem.",
    { detalji: { poruka: e.message, fajl: e.filename, red: e.lineno } });
});
window.addEventListener("unhandledrejection", (e) => {
  obavijesti("Došlo je do neočekivane greške u aplikaciji.", { detalji: { poruka: String(e.reason) } });
});
