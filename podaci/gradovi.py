"""Opštine Crne Gore sa približnim koordinatama centra (geografska širina, dužina)."""

GRADOVI = {
    "Andrijevica": (42.7339, 19.7919),
    "Bar": (42.0931, 19.1003),
    "Berane": (42.8425, 19.8733),
    "Bijelo Polje": (43.0383, 19.7476),
    "Budva": (42.2864, 18.8400),
    "Cetinje": (42.3906, 18.9142),
    "Danilovgrad": (42.5538, 19.1077),
    "Gusinje": (42.5619, 19.8339),
    "Herceg Novi": (42.4531, 18.5375),
    "Kolašin": (42.8223, 19.5165),
    "Kotor": (42.4247, 18.7712),
    "Mojkovac": (42.9604, 19.5833),
    "Nikšić": (42.7731, 18.9445),
    "Petnjica": (42.9089, 19.9644),
    "Plav": (42.5969, 19.9456),
    "Pljevlja": (43.3567, 19.3584),
    "Plužine": (43.1528, 18.8394),
    "Podgorica": (42.4411, 19.2636),
    "Rožaje": (42.8333, 20.1667),
    "Šavnik": (42.9564, 19.0967),
    "Tivat": (42.4350, 18.6961),
    "Tuzi": (42.3656, 19.3314),
    "Ulcinj": (41.9294, 19.2244),
    "Zeta": (42.3350, 19.2300),
    "Žabljak": (43.1542, 19.1231),
}

# Orijentacija krova -> "aspect"/"azimuth" ugao koji koriste PVGIS i Open-Meteo
# (0 = jug, -90 = istok, 90 = zapad, 180 = sjever)
ORIJENTACIJE = {
    "jug": 0,
    "jugoistok": -45,
    "jugozapad": 45,
    "istok": -90,
    "zapad": 90,
    "sjever": 180,
}
