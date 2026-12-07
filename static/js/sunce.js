// Položaj Sunca na nebu - NOAA algoritam (National Oceanic and Atmospheric Administration,
// "Solar Calculator"), tačnost oko 0,01° za godine 1800-2100.
// Vraća visinu (elevaciju) iznad horizonta i azimut mjeren od sjevera u smjeru kazaljke.

const rad = (d) => (d * Math.PI) / 180;
const deg = (r) => (r * 180) / Math.PI;

function julijanskiDan(datumUTC) {
  return datumUTC.getTime() / 86400000 + 2440587.5;
}

export function polozajSunca(datumUTC, lat, lon) {
  const jd = julijanskiDan(datumUTC);
  const t = (jd - 2451545) / 36525;

  const L0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360;
  const M = 357.52911 + t * (35999.05029 - 0.0001537 * t);
  const e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t);
  const C =
    Math.sin(rad(M)) * (1.914602 - t * (0.004817 + 0.000014 * t)) +
    Math.sin(rad(2 * M)) * (0.019993 - 0.000101 * t) +
    Math.sin(rad(3 * M)) * 0.000289;
  const pravaDuzina = L0 + C;
  const omega = 125.04 - 1934.136 * t;
  const lambda = pravaDuzina - 0.00569 - 0.00478 * Math.sin(rad(omega));
  const eps0 = 23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60;
  const eps = eps0 + 0.00256 * Math.cos(rad(omega));
  const deklinacija = Math.asin(Math.sin(rad(eps)) * Math.sin(rad(lambda)));

  const y = Math.tan(rad(eps / 2)) ** 2;
  const jednacinaVremena =
    4 * deg(
      y * Math.sin(2 * rad(L0)) -
      2 * e * Math.sin(rad(M)) +
      4 * e * y * Math.sin(rad(M)) * Math.cos(2 * rad(L0)) -
      0.5 * y * y * Math.sin(4 * rad(L0)) -
      1.25 * e * e * Math.sin(2 * rad(M))
    ); // minuta

  const minutaUTC = datumUTC.getUTCHours() * 60 + datumUTC.getUTCMinutes() + datumUTC.getUTCSeconds() / 60;
  let pravoSuncevoVrijeme = (minutaUTC + jednacinaVremena + 4 * lon) % 1440;
  if (pravoSuncevoVrijeme < 0) pravoSuncevoVrijeme += 1440;
  const satniUgao = rad(pravoSuncevoVrijeme / 4 - 180);

  const phi = rad(lat);
  const cosZenit =
    Math.sin(phi) * Math.sin(deklinacija) + Math.cos(phi) * Math.cos(deklinacija) * Math.cos(satniUgao);
  const zenit = Math.acos(Math.min(1, Math.max(-1, cosZenit)));
  const azimut =
    (deg(Math.atan2(Math.sin(satniUgao), Math.cos(satniUgao) * Math.sin(phi) - Math.tan(deklinacija) * Math.cos(phi))) +
      180 + 360) % 360;

  return { visina: 90 - deg(zenit), azimut, deklinacija: deg(deklinacija) };
}

// Crna Gora: CET (UTC+1), ljetnje računanje vremena CEST (UTC+2)
// od posljednje nedjelje u martu do posljednje nedjelje u oktobru (u 01:00 UTC).
function posljednjaNedjelja(godina, mjesec /* 0-11 */) {
  const d = new Date(Date.UTC(godina, mjesec + 1, 0, 1));
  d.setUTCDate(d.getUTCDate() - d.getUTCDay());
  return d;
}

export function lokalnoUUTC(godina, mjesec /* 1-12 */, dan, sat, minut = 0) {
  const pocetak = posljednjaNedjelja(godina, 2);
  const kraj = posljednjaNedjelja(godina, 9);
  const probno = new Date(Date.UTC(godina, mjesec - 1, dan, sat - 1, minut));
  const pomak = probno >= pocetak && probno < kraj ? 2 : 1;
  return new Date(Date.UTC(godina, mjesec - 1, dan, sat - pomak, minut));
}

// Visina sunca u podne na zimsku kratkodnevicu: koristi se za razmak redova panela na ravnom krovu
export function minimalnaVisinaPodne(lat) {
  return 90 - Math.abs(lat) - 23.44;
}
