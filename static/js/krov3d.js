// 3D konfigurator krova (Three.js): tip krova, dimenzije, nagib, orijentacija,
// automatski raspored panela po svakoj površini i simulacija sunca sa sjenkama.
//
// Koordinatni sistem scene: x = istok, y = gore, z = jug (sjever je -z).
// Kuća se gradi tako da joj je glavna površina krova okrenuta ka +z, pa se cijela
// kuća rotira oko y ose prema izabranom azimutu.
// Azimut (kao u PVGIS-u i Open-Meteo): 0 = jug, -90 = istok, 90 = zapad, 180 = sjever.

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { polozajSunca, lokalnoUUTC, minimalnaVisinaPodne } from "./sunce.js";

const rad = (d) => (d * Math.PI) / 180;
const deg = (r) => (r * 180) / Math.PI;

// Oslobađa memoriju grafičke (geometrije i materijale) objekta i svega u njemu. Teksture se
// ne diraju: zajedničke su (teksture()) i koriste se ponovo pri svakom crtanju.
function oslobodi(objekat) {
  objekat.traverse((o) => {
    if (o.geometry) o.geometry.dispose();
    const m = o.material;
    if (Array.isArray(m)) m.forEach((x) => x && x.dispose());
    else if (m) m.dispose();
  });
}

// ---------------------------------------------------------------- geometrija površina
// Svaka površina: polygon u lokalnim 2D koordinatama (u = duž strehe, v = uz nagib od strehe),
// plus 3D baza (O = sredina strehe, U, V, N) u koordinatama kuće.

function bazaZaPravac(d, nagib, udaljenostStrehe, visinaStrehe) {
  // d: horizontalni jedinični vektor ka kome je površina okrenuta (nizbrdo)
  const c = Math.cos(rad(nagib)), s = Math.sin(rad(nagib));
  const O = new THREE.Vector3(d.x * udaljenostStrehe, visinaStrehe, d.z * udaljenostStrehe);
  const V = new THREE.Vector3(-d.x * c, s, -d.z * c);           // uz nagib (ka sljemenu)
  const U = new THREE.Vector3(0, 1, 0).cross(d).normalize();    // duž strehe
  const N = new THREE.Vector3().crossVectors(U, V).normalize(); // normala (napolje)
  return { O, U, V, N };
}

export function napraviPovrsi(k) {
  const { tip, duzina: L, sirina: W, nagib, visina: h } = k;
  const t = Math.tan(rad(nagib));
  const cosB = Math.cos(rad(nagib));
  const juzno = new THREE.Vector3(0, 0, 1), sjeverno = new THREE.Vector3(0, 0, -1);
  const istocno = new THREE.Vector3(1, 0, 0), zapadno = new THREE.Vector3(-1, 0, 0);
  const pravougaonik = (dU, dV) => [[-dU / 2, 0], [dU / 2, 0], [dU / 2, dV], [-dU / 2, dV]];

  if (tip === "jednovodni") {
    const nagibDuz = W / cosB;
    return [{ id: "glavna", naziv: "Krov", nagib, ...bazaZaPravac(juzno, nagib, W / 2, h), poligon: pravougaonik(L, nagibDuz) }];
  }
  if (tip === "dvovodni") {
    const nagibDuz = W / 2 / cosB;
    return [
      { id: "glavna", naziv: "Prednja strana", nagib, ...bazaZaPravac(juzno, nagib, W / 2, h), poligon: pravougaonik(L, nagibDuz) },
      { id: "zadnja", naziv: "Zadnja strana", nagib, ...bazaZaPravac(sjeverno, nagib, W / 2, h), poligon: pravougaonik(L, nagibDuz) },
    ];
  }
  if (tip === "cetvorovodni") {
    // Sve 4 površine imaju isti nagib, pa se sljeme diže do pola KRAĆE strane kuće.
    // Sljeme ide duž duže strane: na dužoj strani je trapez, na kraćoj trougao (važi i kad je L < W).
    const s = Math.min(L, W) / 2 / cosB;
    const ploha = (osnova, vrh) => (vrh > 1e-9
      ? [[-osnova / 2, 0], [osnova / 2, 0], [vrh / 2, s], [-vrh / 2, s]]
      : [[-osnova / 2, 0], [osnova / 2, 0], [0, s]]);
    const prednja = ploha(L, Math.max(0, L - W));
    const bocna = ploha(W, Math.max(0, W - L));
    return [
      { id: "glavna", naziv: "Prednja strana", nagib, ...bazaZaPravac(juzno, nagib, W / 2, h), poligon: prednja },
      { id: "zadnja", naziv: "Zadnja strana", nagib, ...bazaZaPravac(sjeverno, nagib, W / 2, h), poligon: prednja },
      { id: "desna", naziv: "Desna bočna", nagib, ...bazaZaPravac(istocno, nagib, L / 2, h), poligon: bocna },
      { id: "lijeva", naziv: "Lijeva bočna", nagib, ...bazaZaPravac(zapadno, nagib, L / 2, h), poligon: bocna },
    ];
  }
  // ravni krov: paneli na nosačima pod uglom k.nagibNosaca, okrenuti kao glavna strana kuće
  return [{ id: "glavna", naziv: "Ravni krov (nosači)", nagib: k.nagibNosaca, ravni: true,
            O: new THREE.Vector3(0, h, W / 2), U: new THREE.Vector3(1, 0, 0),
            V: new THREE.Vector3(0, 0, -1), N: new THREE.Vector3(0, 1, 0),
            poligon: pravougaonik(L, W) }];
}

// ---------------------------------------------------------------- raspored panela
function unutraSaIvicom(p, poligon, ivica) {
  // konveksan poligon, tjemena u smjeru suprotnom od kazaljke: tačka mora biti >= ivica od svake ivice
  for (let i = 0; i < poligon.length; i++) {
    const [ax, ay] = poligon[i];
    const [bx, by] = poligon[(i + 1) % poligon.length];
    const ex = bx - ax, ey = by - ay;
    const duz = Math.hypot(ex, ey);
    if ((ex * (p[1] - ay) - ey * (p[0] - ax)) / duz < ivica - 1e-9) return false;
  }
  return true;
}

function panelStaje(u, v, sir, vis, poligon, ivica) {
  return [[u, v], [u + sir, v], [u + sir, v + vis], [u, v + vis]].every((p) => unutraSaIvicom(p, poligon, ivica));
}

function rasporediNaKosoj(poligon, sir, vis, razmak, ivica) {
  const us = poligon.map((p) => p[0]), vs = poligon.map((p) => p[1]);
  const uMin = Math.min(...us), uMax = Math.max(...us), vMax = Math.max(...vs);
  const korak = 0.02, paneli = [];
  for (let v = ivica; v + vis <= vMax - ivica + 1e-9; v += vis + razmak) {
    const red = [];
    for (let u = uMin; u + sir <= uMax + 1e-9; ) {
      if (panelStaje(u, v, sir, vis, poligon, ivica)) { red.push(u); u += sir + razmak; } else u += korak;
    }
    if (!red.length) continue;
    // centriraj red: najveći pomak udesno pri kome svi paneli i dalje staju, pa pola od toga
    let pomak = 0;
    while (red.every((u) => panelStaje(u + pomak + korak, v, sir, vis, poligon, ivica))) pomak += korak;
    red.forEach((u) => paneli.push({ u: u + pomak / 2 + sir / 2, v: v + vis / 2 }));
  }
  return paneli;
}

function rasporediNaRavnom(L, W, k, ivica, razmak) {
  // redovi na nosačima; razmak redova tako da se ne zasjenjuju u podne na zimsku kratkodnevicu
  const beta = rad(k.nagibNosaca);
  const alfa = rad(Math.max(5, minimalnaVisinaPodne(k.lat)));
  let najbolje = { paneli: [], sir: 0, vis: 0 };
  for (const [sir, vis] of [[k.panelSirina, k.panelDuzina], [k.panelDuzina, k.panelSirina]]) {
    const dubina = vis * Math.cos(beta);
    const korakReda = dubina + (beta > 0 ? (vis * Math.sin(beta)) / Math.tan(alfa) : razmak);
    const kolona = Math.floor((L - 2 * ivica + razmak) / (sir + razmak));
    const paneli = [];
    if (kolona > 0) {
      for (let z = ivica; z + dubina <= W - ivica + 1e-9; z += korakReda) {
        const pocetak = -((kolona * (sir + razmak) - razmak) / 2);
        for (let i = 0; i < kolona; i++) paneli.push({ u: pocetak + i * (sir + razmak) + sir / 2, v: z + dubina / 2 });
      }
    }
    if (paneli.length > najbolje.paneli.length) najbolje = { paneli, sir, vis };
  }
  return najbolje;
}

export function rasporedPanela(povrs, k) {
  const razmak = 0.02, ivica = k.ivica;
  if (povrs.ravni) return rasporediNaRavnom(k.duzina, k.sirina, k, ivica, razmak);
  const uspravno = rasporediNaKosoj(povrs.poligon, k.panelSirina, k.panelDuzina, razmak, ivica);
  const polozeno = rasporediNaKosoj(povrs.poligon, k.panelDuzina, k.panelSirina, razmak, ivica);
  return uspravno.length >= polozeno.length
    ? { paneli: uspravno, sir: k.panelSirina, vis: k.panelDuzina }
    : { paneli: polozeno, sir: k.panelDuzina, vis: k.panelSirina };
}

function povrsinaPoligona(p) {
  let s = 0;
  for (let i = 0; i < p.length; i++) {
    const [ax, ay] = p[i], [bx, by] = p[(i + 1) % p.length];
    s += ax * by - bx * ay;
  }
  return Math.abs(s) / 2;
}

// ---------------------------------------------------------------- teksture (crtaju se u kodu, bez slika)
function platno(w, h, crtaj) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  crtaj(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 4;
  return t;
}

function slucajni(seme) { // deterministički generator, da tekstura bude ista pri svakom crtanju
  let x = seme;
  return () => ((x = (x * 16807) % 2147483647) / 2147483647);
}

const TEKSTURE = {};
function teksture() {
  if (TEKSTURE.crijep) return TEKSTURE;
  // crijep: 1 m x 1 m, 4 reda po 25 cm, valoviti kanalice
  TEKSTURE.crijep = platno(256, 256, (g, w, h) => {
    const r = slucajni(7);
    g.fillStyle = "#a4472c"; g.fillRect(0, 0, w, h);
    for (let red = 0; red < 4; red++) {
      for (let k = 0; k < 8; k++) {
        const x = k * 32 + (red % 2) * 16, y = red * 64;
        const sjena = 0.85 + r() * 0.25;
        const gr = g.createLinearGradient(x, 0, x + 32, 0);
        gr.addColorStop(0, `rgba(90,30,18,${0.55 * sjena})`);
        gr.addColorStop(0.5, `rgba(214,120,84,${0.35 * sjena})`);
        gr.addColorStop(1, `rgba(90,30,18,${0.55 * sjena})`);
        g.fillStyle = gr; g.fillRect(x, y, 32, 64);
        g.fillStyle = "rgba(60,18,10,.45)"; g.fillRect(x, y + 58, 32, 6);
      }
    }
  });
  // fasada: blaga struktura maltera
  TEKSTURE.fasada = platno(256, 256, (g, w, h) => {
    const r = slucajni(3);
    g.fillStyle = "#efe7d8"; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 2500; i++) {
      g.fillStyle = r() > 0.5 ? "rgba(255,255,255,.18)" : "rgba(120,100,80,.07)";
      g.fillRect(r() * w, r() * h, 2, 2);
    }
  });
  // trava
  TEKSTURE.trava = platno(256, 256, (g, w, h) => {
    const r = slucajni(11);
    g.fillStyle = "#8db46a"; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 6000; i++) {
      const v = r();
      g.fillStyle = v > 0.66 ? "rgba(60,110,40,.35)" : v > 0.33 ? "rgba(170,205,120,.3)" : "rgba(110,150,70,.3)";
      g.fillRect(r() * w, r() * h, 1.5, 3);
    }
  });
  // panel: 108 polućelija (6 x 18), tamnoplave ćelije, srebrne linije, crni okvir
  TEKSTURE.panel = platno(192, 288, (g, w, h) => {
    g.fillStyle = "#111a26"; g.fillRect(0, 0, w, h);
    const ok = 6, kol = 6, redova = 18;
    const cw = (w - 2 * ok) / kol, ch = (h - 2 * ok) / redova;
    for (let i = 0; i < kol; i++) {
      for (let j = 0; j < redova; j++) {
        const x = ok + i * cw, y = ok + j * ch;
        const gr = g.createLinearGradient(x, y, x + cw, y + ch);
        gr.addColorStop(0, "#1f3a5f"); gr.addColorStop(1, "#152a46");
        g.fillStyle = gr; g.fillRect(x + 1, y + 1, cw - 2, ch - 2);
        g.fillStyle = "rgba(200,215,230,.35)";
        g.fillRect(x + cw * 0.33, y + 1, 1, ch - 2); g.fillRect(x + cw * 0.66, y + 1, 1, ch - 2);
      }
    }
    g.fillStyle = "rgba(220,230,240,.5)"; g.fillRect(ok, h / 2 - 1, w - 2 * ok, 2); // sredina polućelijskog modula
  });
  TEKSTURE.panel.wrapS = TEKSTURE.panel.wrapT = THREE.ClampToEdgeWrapping;
  return TEKSTURE;
}

function nebo(dan) {
  return platno(4, 256, (g, w, h) => {
    const gr = g.createLinearGradient(0, 0, 0, h);
    if (dan) { gr.addColorStop(0, "#6fa8dc"); gr.addColorStop(0.55, "#bcd8ef"); gr.addColorStop(1, "#e9f2f8"); }
    else { gr.addColorStop(0, "#0b1624"); gr.addColorStop(1, "#2a3946"); }
    g.fillStyle = gr; g.fillRect(0, 0, w, h);
  });
}

// mreža (ploha) iz poligona u (u, v) koordinatama površine, sa UV koordinatama u metrima
function plohaIzPoligona(p, poligon, materijal, uvSkala = 1) {
  const tacke = poligon.map(([u, v]) => p.O.clone().addScaledVector(p.U, u).addScaledVector(p.V, v));
  const poz = [], uv = [];
  for (let i = 1; i < tacke.length - 1; i++) {
    [0, i, i + 1].forEach((j) => {
      poz.push(tacke[j].x, tacke[j].y, tacke[j].z);
      uv.push(poligon[j][0] * uvSkala, poligon[j][1] * uvSkala);
    });
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(poz, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.computeVertexNormals();
  const m = new THREE.Mesh(g, materijal);
  m.castShadow = m.receiveShadow = true;
  return m;
}

// ---------------------------------------------------------------- scena
const STREHA = 0.45; // prepust krova preko zidova (m), samo za izgled

export class Konfigurator {
  constructor(kontejner, onPromjena) {
    this.kontejner = kontejner;
    this.onPromjena = onPromjena;
    this.k = {
      tip: "dvovodni", duzina: 10, sirina: 8, nagib: 30, azimut: 0, visina: 5.6, nagibNosaca: 15,
      panelDuzina: 1.722, panelSirina: 1.134, ivica: 0.3, lat: 42.4411, lon: 19.2636,
      mjesec: 6, sat: 12, iskljucene: new Set(),
    };
    this.rucno = new Set(); // površine koje je korisnik ručno uključio/isključio
    this.raspodjela = null; // broj panela po površini nakon izračuna
    const t = teksture();

    this.scena = new THREE.Scene();
    this.nebo = { dan: nebo(true), noc: nebo(false) };
    this.scena.background = this.nebo.dan;
    this.scena.fog = new THREE.Fog(0xe2edf5, 70, 160);
    this.kamera = new THREE.PerspectiveCamera(40, 1, 0.1, 500);
    this.kamera.position.set(19, 14, 23);
    // Telefoni (prst kao pokazivač): lakša podešavanja, da slabiji GPU i stariji iPhone ne izgube WebGL.
    // preserveDrawingBuffer nije potreban: slika() crta i čita platno u istom koraku.
    const mobilni = window.matchMedia && matchMedia("(pointer: coarse)").matches;
    this.renderer = new THREE.WebGLRenderer({ antialias: !mobilni || window.devicePixelRatio < 2 });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;
    kontejner.appendChild(this.renderer.domElement);
    const platno = this.renderer.domElement;
    // WebGL se na telefonu može izgubiti (malo memorije, aplikacija u pozadini): pokušaj obnove
    platno.addEventListener("webglcontextlost", (e) => { e.preventDefault(); this.izgubljen = true; });
    platno.addEventListener("webglcontextrestored", () => { this.izgubljen = false; this.izgradi(false); this.osvjezi(); });

    this.kontrole = new OrbitControls(this.kamera, platno);
    this.kontrole.target.set(0, 3.5, 0);
    this.kontrole.maxPolarAngle = rad(86);
    this.kontrole.minDistance = 8;
    this.kontrole.maxDistance = 80;
    this.kontrole.enableDamping = true;
    // Prst koji ide gore-dolje preko 3D prikaza pomjera stranicu (ne zarobi korisnika u prikazu);
    // okretanje kuće ide prevlačenjem lijevo-desno, a približavanje sa dva prsta.
    platno.style.touchAction = "pan-y";
    // Na računaru točkić miša pomjera stranicu, a zumira tek kad se klikne na prikaz.
    if (!mobilni) {
      this.kontrole.enableZoom = false;
      platno.addEventListener("pointerdown", () => { this.kontrole.enableZoom = true; });
      platno.addEventListener("pointerleave", () => { this.kontrole.enableZoom = false; });
    }
    this.kontrole.addEventListener("change", () => this.osvjezi());

    this.nebeskoSvjetlo = new THREE.HemisphereLight(0xdbe9f7, 0x6f8a55, 0.75);
    this.scena.add(this.nebeskoSvjetlo);
    this.sunce = new THREE.DirectionalLight(0xfff1d6, 2.4);
    this.sunce.castShadow = true;
    this.sunce.shadow.mapSize.set(mobilni ? 1024 : 2048, mobilni ? 1024 : 2048);
    this.sunce.shadow.bias = -0.0004;
    this.sunce.shadow.normalBias = 0.02;
    Object.assign(this.sunce.shadow.camera, { left: -24, right: 24, top: 24, bottom: -24, near: 1, far: 140 });
    this.scena.add(this.sunce, this.sunce.target);
    this.suncevaKugla = new THREE.Mesh(new THREE.SphereGeometry(1.6, 24, 16), new THREE.MeshBasicMaterial({ color: 0xffd36b, fog: false }));
    this.scena.add(this.suncevaKugla);

    t.trava.repeat.set(30, 30);
    const tlo = new THREE.Mesh(new THREE.CircleGeometry(90, 72), new THREE.MeshLambertMaterial({ map: t.trava }));
    tlo.rotation.x = -Math.PI / 2;
    tlo.receiveShadow = true;
    this.scena.add(tlo);
    this.dodajKompas();

    this.kuca = new THREE.Group();
    this.scena.add(this.kuca);
    this.putanja = null;

    if ("ResizeObserver" in window) new ResizeObserver(() => this.velicina()).observe(kontejner);
    else window.addEventListener("resize", () => this.velicina());
    this.velicina();
    this.izgradi();

    // Crta se samo kad se nešto promijeni i samo dok je prikaz na ekranu (baterija, zagrijavanje telefona).
    this.vidljiv = true;
    this.treba = true;
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(([e]) => { this.vidljiv = e.isIntersecting; if (this.vidljiv) this.treba = true; })
        .observe(kontejner);
    }
    const petlja = () => {
      requestAnimationFrame(petlja);
      if (!this.vidljiv || this.izgubljen || document.hidden) return;
      const kretanje = this.kontrole.update(); // true dok traje usporavanje okretanja
      if (kretanje || this.treba) {
        this.treba = false;
        this.renderer.render(this.scena, this.kamera);
      }
    };
    petlja();
  }

  osvjezi() { this.treba = true; }

  velicina() {
    const w = this.kontejner.clientWidth || 600, h = this.kontejner.clientHeight || 400;
    this.renderer.setSize(w, h, false); // false: veličinu na ekranu određuje CSS (100% kontejnera)
    this.kamera.aspect = w / h;
    // na uskim ekranima kamera ide malo dalje, da cijela kuća stane u kadar
    this.kamera.fov = w < 520 ? 52 : 40;
    this.kamera.updateProjectionMatrix();
    this.osvjezi();
  }

  natpis(tekst, boja = "#163a52") {
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const g = c.getContext("2d");
    g.fillStyle = "rgba(255,255,255,.85)";
    g.beginPath(); g.arc(64, 64, 52, 0, Math.PI * 2); g.fill();
    g.fillStyle = boja;
    g.font = "bold 72px Inter, Arial, sans-serif";
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.fillText(tekst, 64, 68);
    // depthTest: oznaka iza kuće se sakrije iza nje, umjesto da se nacrta preko zida
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: true, fog: false }));
    s.scale.set(2.4, 2.4, 1);
    return s;
  }

  dodajKompas() {
    const r = 22;
    const prsten = new THREE.Mesh(new THREE.RingGeometry(r - 0.07, r + 0.07, 128),
      new THREE.MeshBasicMaterial({ color: 0x163a52, transparent: true, opacity: 0.35 }));
    prsten.rotation.x = -Math.PI / 2;
    prsten.position.y = 0.03;
    this.scena.add(prsten);
    [["S", 0, -r, "#c2412d"], ["J", 0, r], ["I", r, 0], ["Z", -r, 0]].forEach(([t, x, z, b]) => {
      const s = this.natpis(t, b);
      s.position.set(x * 1.08, 1.4, z * 1.08);
      this.scena.add(s);
    });
  }

  postavi(izmjene) {
    const promijenjenTip = "tip" in izmjene && izmjene.tip !== this.k.tip;
    Object.assign(this.k, izmjene);
    if (promijenjenTip) { this.rucno.clear(); this.k.iskljucene.clear(); }
    // Dužina i širina se ne zamjenjuju ni kod četvorovodnog krova, da kuća ostane okrenuta kako je
    // korisnik izabrao; geometrija (napraviPovrsi) radi i kad je dužina manja od širine.
    this.raspodjela = null;
    this.izgradi();
  }

  ukljuci(id, da) {
    this.rucno.add(id);
    if (da) this.k.iskljucene.delete(id); else this.k.iskljucene.add(id);
    this.raspodjela = null;
    this.izgradi();
  }

  prikaziRaspodjelu(raspodjela) {
    this.raspodjela = raspodjela; // {id: brojPanela}
    this.izgradi(false);
  }

  ugaoRotacije() {
    // pravac glavne površine: azimut od sjevera A = 180 + azimut; rotacija tako da lokalni +z ide u taj pravac
    return Math.PI - rad(180 + this.k.azimut);
  }

  // ---------------------------------------------------------------- dijelovi kuće
  dodaj(mesh, sjena = true) {
    mesh.castShadow = sjena;
    mesh.receiveShadow = true;
    this.kuca.add(mesh);
    return mesh;
  }

  prozor(x, y, z, smjer, sirina = 1.2, visina = 1.3) {
    // smjer: "z+", "z-", "x+", "x-" (zid na koji se prozor stavlja)
    const grupa = new THREE.Group();
    const okvir = new THREE.MeshStandardMaterial({ color: 0xf7f7f4, roughness: 0.6 });
    const staklo = new THREE.MeshStandardMaterial({ color: 0x7fa6c4, roughness: 0.08, metalness: 0.5 });
    const d = 0.08;
    grupa.add(new THREE.Mesh(new THREE.BoxGeometry(sirina + 0.16, visina + 0.16, d), okvir));
    const s = new THREE.Mesh(new THREE.BoxGeometry(sirina, visina, d + 0.01), staklo);
    grupa.add(s);
    const precka = new THREE.Mesh(new THREE.BoxGeometry(0.06, visina, d + 0.03), okvir);
    grupa.add(precka);
    const klupica = new THREE.Mesh(new THREE.BoxGeometry(sirina + 0.3, 0.06, 0.22), okvir);
    klupica.position.set(0, -visina / 2 - 0.1, 0.08);
    grupa.add(klupica);
    grupa.position.set(x, y, z);
    grupa.rotation.y = { "z+": 0, "z-": Math.PI, "x+": Math.PI / 2, "x-": -Math.PI / 2 }[smjer];
    grupa.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    this.kuca.add(grupa);
  }

  prozoriNaZidu(duzinaZida, smjer, pozicija, sprat, izostavi = []) {
    const broj = Math.max(1, Math.floor(duzinaZida / 3.2));
    for (let i = 0; i < broj; i++) {
      const t = -duzinaZida / 2 + (duzinaZida / broj) * (i + 0.5);
      if (izostavi.some((x) => Math.abs(x - t) < 1.1)) continue;
      const y = sprat === 0 ? 1.55 : 4.25;
      if (smjer[0] === "z") this.prozor(t, y, pozicija, smjer);
      else this.prozor(pozicija, y, t, smjer);
    }
  }

  izgradi(javi = true) {
    const k = this.k, t = teksture();
    oslobodi(this.kuca); // bez ovoga svaki pomak klizača ostavlja geometrije u memoriji grafičke
    this.kuca.clear();
    this.kuca.rotation.y = this.ugaoRotacije();
    const L = k.duzina, W = k.sirina, h = k.visina;
    const tanB = Math.tan(rad(k.nagib));

    // materijali
    t.fasada.repeat.set(1, 1);
    const fasada = new THREE.MeshStandardMaterial({ map: t.fasada, roughness: 0.95 });
    const sokl = new THREE.MeshStandardMaterial({ color: 0x8b8378, roughness: 0.9 });
    const crijep = new THREE.MeshStandardMaterial({ map: t.crijep, roughness: 0.75, side: THREE.DoubleSide });
    const lim = new THREE.MeshStandardMaterial({ color: 0x5d6770, roughness: 0.5, metalness: 0.4 });
    const daska = new THREE.MeshStandardMaterial({ color: 0xf4f1ea, roughness: 0.7 });

    // zidovi + sokla
    const zidovi = this.dodaj(new THREE.Mesh(new THREE.BoxGeometry(L, h, W), fasada));
    zidovi.position.y = h / 2;
    const s = this.dodaj(new THREE.Mesh(new THREE.BoxGeometry(L + 0.08, 0.5, W + 0.08), sokl));
    s.position.y = 0.25;

    // vrata sa nadstrešnicom i stepenikom
    const drvo = new THREE.MeshStandardMaterial({ color: 0x6b4428, roughness: 0.6 });
    const vrata = this.dodaj(new THREE.Mesh(new THREE.BoxGeometry(1.05, 2.15, 0.08), drvo));
    vrata.position.set(0, 0.5 + 1.07, W / 2 + 0.03);
    const dovratak = this.dodaj(new THREE.Mesh(new THREE.BoxGeometry(1.3, 2.35, 0.06), daska));
    dovratak.position.set(0, 0.5 + 1.12, W / 2 + 0.01);
    const kvaka = this.dodaj(new THREE.Mesh(new THREE.SphereGeometry(0.05), lim), false);
    kvaka.position.set(0.38, 1.6, W / 2 + 0.1);
    const nadstresnica = this.dodaj(new THREE.Mesh(new THREE.BoxGeometry(1.9, 0.1, 1.0), lim));
    nadstresnica.position.set(0, 2.95, W / 2 + 0.5);
    const stepenik = this.dodaj(new THREE.Mesh(new THREE.BoxGeometry(1.8, 0.25, 1.1),
      new THREE.MeshStandardMaterial({ color: 0xb9b3a8, roughness: 0.9 })));
    stepenik.position.set(0, 0.125, W / 2 + 0.55);

    // prozori na sva četiri zida, prizemlje i sprat
    for (const sprat of h >= 5 ? [0, 1] : [0]) {
      this.prozoriNaZidu(L, "z+", W / 2 + 0.02, sprat, sprat === 0 ? [0] : []);
      this.prozoriNaZidu(L, "z-", -W / 2 - 0.02, sprat);
      this.prozoriNaZidu(W, "x+", L / 2 + 0.02, sprat);
      this.prozoriNaZidu(W, "x-", -L / 2 - 0.02, sprat);
    }

    // krov za prikaz: isti nagib i iste ravni, ali sa prepustom (streha) preko zidova
    this.povrsi = napraviPovrsi(k);
    if (k.tip === "ravni") {
      const ploca = this.dodaj(new THREE.Mesh(new THREE.BoxGeometry(L + 0.2, 0.3, W + 0.2),
        new THREE.MeshStandardMaterial({ color: 0x9a9a96, roughness: 0.95 })));
      ploca.position.y = h + 0.15;
      // atika (nizak zid oko ravnog krova)
      const at = new THREE.MeshStandardMaterial({ color: 0xe6dccb, roughness: 0.9 });
      [[L + 0.2, 0.2, 0, W / 2], [L + 0.2, 0.2, 0, -W / 2], [0.2, W + 0.2, L / 2, 0], [0.2, W + 0.2, -L / 2, 0]]
        .forEach(([a, b, x, z]) => {
          const m = this.dodaj(new THREE.Mesh(new THREE.BoxGeometry(a, 0.45, b), at));
          m.position.set(x, h + 0.5, z);
        });
    } else {
      const sp = STREHA;
      const prikaz = napraviPovrsi({ ...k, duzina: L + 2 * sp, sirina: W + 2 * sp, visina: h - sp * tanB });
      for (const p of prikaz) {
        this.dodaj(plohaIzPoligona(p, p.poligon, crijep, 1));
        // čeona daska i oluk duž strehe
        const [a, b] = [p.poligon[0], p.poligon[1]];
        const duz = b[0] - a[0];
        const sredina = p.O.clone().addScaledVector(p.U, (a[0] + b[0]) / 2);
        const gore = new THREE.Vector3(0, 1, 0);
        const napolje = new THREE.Vector3().crossVectors(p.U, gore).normalize();
        const fas = this.dodaj(new THREE.Mesh(new THREE.BoxGeometry(duz, 0.22, 0.04), daska));
        fas.position.copy(sredina).add(new THREE.Vector3(0, -0.1, 0));
        fas.setRotationFromMatrix(new THREE.Matrix4().makeBasis(p.U.clone().normalize(), gore, napolje));
        const oluk = this.dodaj(new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, duz, 10), lim));
        oluk.position.copy(sredina).add(new THREE.Vector3(0, -0.2, 0)).addScaledVector(napolje, 0.09);
        oluk.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), p.U.clone().normalize());
      }
      // zabati (trouglovi zidova ispod krova)
      const zabati = [];
      if (k.tip === "dvovodni") {
        const vr = (W / 2) * tanB;
        [-L / 2, L / 2].forEach((x) => zabati.push([[x, h, W / 2], [x, h, -W / 2], [x, h + vr, 0]]));
      } else if (k.tip === "jednovodni") {
        const vr = W * tanB;
        [-L / 2, L / 2].forEach((x) => zabati.push([[x, h, W / 2], [x, h, -W / 2], [x, h + vr, -W / 2]]));
        zabati.push([[-L / 2, h, -W / 2], [L / 2, h, -W / 2], [L / 2, h + vr, -W / 2]]);
        zabati.push([[-L / 2, h, -W / 2], [L / 2, h + vr, -W / 2], [-L / 2, h + vr, -W / 2]]);
      }
      zabati.forEach((tr) => {
        const g = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(tr.flat(), 3));
        const uv = tr.map(([x, y, z]) => [Math.abs(x) > L / 2 - 0.01 ? z / 4 : x / 4, y / 4]).flat();
        g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
        g.computeVertexNormals();
        const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ map: t.fasada, roughness: 0.95, side: THREE.DoubleSide }));
        this.dodaj(m);
      });
    }

    // ---------------- paneli
    const panelMat = new THREE.MeshStandardMaterial({ map: t.panel, roughness: 0.22, metalness: 0.35 });
    const panelPozadina = new THREE.MeshStandardMaterial({ color: 0x2b2f33, roughness: 0.8 });
    const panelNeaktivan = new THREE.MeshStandardMaterial({ color: 0x1d3557, transparent: true, opacity: 0.16, depthWrite: false });
    const nosacMat = new THREE.MeshStandardMaterial({ color: 0xb7bcc2, roughness: 0.4, metalness: 0.7 });

    this.podaciPovrsi = [];
    const kvat = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), this.kuca.rotation.y);

    for (const p of this.povrsi) {
      // stvarni azimut ove površine poslije rotacije kuće (iz normale)
      const n = (p.ravni ? new THREE.Vector3(0, 0, 1) : p.N.clone().setY(0)).normalize().applyQuaternion(kvat);
      let azimut = deg(Math.atan2(n.x, -n.z)) - 180; // atan2 daje azimut od sjevera; -180 -> od juga
      if (azimut <= -180) azimut += 360;
      if (azimut > 180) azimut -= 360;

      // automatski: površine okrenute ka sjeveru (|azimut| > 112,5°) su isključene, osim ako je korisnik odlučio
      if (!this.rucno.has(p.id)) {
        if (Math.abs(azimut) > 112.5) k.iskljucene.add(p.id); else k.iskljucene.delete(p.id);
      }
      const ukljucena = !k.iskljucene.has(p.id);
      const r = rasporedPanela(p, k);
      const povrsina = p.ravni ? L * W : povrsinaPoligona(p.poligon);
      const prikazati = this.raspodjela ? (this.raspodjela[p.id] || 0) : (ukljucena ? r.paneli.length : 0);

      r.paneli.forEach((pan, i) => {
        const aktivan = i < prikazati;
        if (!aktivan && !ukljucena) return;
        const sir = r.sir - 0.02, vis = r.vis - 0.02;
        // tekstura ćelija ide uz dužu stranu panela
        const lezi = sir > vis;
        const grupa = new THREE.Group();
        if (aktivan) {
          const lice = new THREE.Mesh(new THREE.PlaneGeometry(lezi ? vis : sir, lezi ? sir : vis), panelMat);
          if (lezi) lice.rotation.z = Math.PI / 2;
          lice.position.z = 0.021;
          lice.receiveShadow = true;
          grupa.add(lice);
          const tijelo = new THREE.Mesh(new THREE.BoxGeometry(sir, vis, 0.04), panelPozadina);
          tijelo.castShadow = tijelo.receiveShadow = true;
          grupa.add(tijelo);
        } else {
          grupa.add(new THREE.Mesh(new THREE.BoxGeometry(sir, vis, 0.04), panelNeaktivan));
        }
        if (p.ravni) {
          const beta = rad(k.nagibNosaca);
          const yc = h + 0.3 + (r.vis / 2) * Math.sin(beta) + 0.12;
          grupa.position.set(pan.u, yc, W / 2 - pan.v);
          grupa.rotation.x = -(Math.PI / 2 - beta);
          if (aktivan && beta > 0) {
            // zadnje nožice nosača
            const visNoge = r.vis * Math.sin(beta) + 0.12;
            [-sir / 2 + 0.15, sir / 2 - 0.15].forEach((dx) => {
              const noga = this.dodaj(new THREE.Mesh(new THREE.BoxGeometry(0.04, visNoge, 0.04), nosacMat));
              noga.position.set(pan.u + dx, h + 0.3 + visNoge / 2, W / 2 - pan.v - (r.vis / 2) * Math.cos(beta));
            });
          }
        } else {
          grupa.position.copy(p.O.clone().addScaledVector(p.U, pan.u).addScaledVector(p.V, pan.v).addScaledVector(p.N, 0.09));
          grupa.setRotationFromMatrix(new THREE.Matrix4().makeBasis(p.U, p.V, p.N));
        }
        this.kuca.add(grupa);
      });

      this.podaciPovrsi.push({
        id: p.id, naziv: p.naziv, azimut: Math.round(azimut), nagib: Math.round(p.nagib),
        povrsina_m2: Math.round(povrsina * 10) / 10, max_panela: r.paneli.length, ukljucena,
      });
    }

    this.postaviSunce();
    if (javi && this.onPromjena) this.onPromjena(this.podaciPovrsi);
  }

  postaviSunce() {
    const k = this.k;
    const godina = new Date().getFullYear();
    const sp = polozajSunca(lokalnoUUTC(godina, k.mjesec, 21, Math.floor(k.sat), Math.round((k.sat % 1) * 60)), k.lat, k.lon);
    const pravac = (vis, az) => new THREE.Vector3(
      Math.sin(rad(az)) * Math.cos(rad(vis)), Math.sin(rad(vis)), -Math.cos(rad(az)) * Math.cos(rad(vis)));
    const d = pravac(sp.visina, sp.azimut);
    const iznad = sp.visina > 0;
    this.sunce.position.copy(d.clone().multiplyScalar(70));
    this.sunce.intensity = iznad ? 2.4 : 0;
    this.nebeskoSvjetlo.intensity = iznad ? 0.75 : 0.25;
    this.suncevaKugla.visible = iznad;
    this.suncevaKugla.position.copy(d.clone().multiplyScalar(48));
    this.scena.background = iznad ? this.nebo.dan : this.nebo.noc;
    this.scena.fog.color.set(iznad ? 0xe2edf5 : 0x2a3946);

    // dnevna putanja sunca za izabrani dan
    if (this.putanja) { this.scena.remove(this.putanja); oslobodi(this.putanja); this.putanja = null; }
    const tacke = [];
    for (let m = 0; m <= 24 * 60; m += 10) {
      const p = polozajSunca(lokalnoUUTC(godina, k.mjesec, 21, Math.floor(m / 60), m % 60), k.lat, k.lon);
      if (p.visina > 0) tacke.push(pravac(p.visina, p.azimut).multiplyScalar(48));
    }
    if (tacke.length > 1) {
      this.putanja = new THREE.Line(new THREE.BufferGeometry().setFromPoints(tacke),
        new THREE.LineDashedMaterial({ color: 0xf4a524, dashSize: 1, gapSize: 0.6, fog: false }));
      this.putanja.computeLineDistances();
      this.scena.add(this.putanja);
    }
    this.polozaj = sp;
    this.osvjezi();
    return sp;
  }

  postaviVrijeme(mjesec, sat) {
    this.k.mjesec = mjesec;
    this.k.sat = sat;
    return this.postaviSunce();
  }

  slika() {
    this.renderer.render(this.scena, this.kamera);
    return this.renderer.domElement.toDataURL("image/png");
  }
}
