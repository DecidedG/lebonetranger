"""Airports offered in the departure / arrival pickers.

The list covers Beirut plus every city that has a Lebanese diaspora group on
https://libanais-a.com/community-map (collected November 2026). Cities without
an airport of their own are listed in ``aliases`` of the nearest airport, so
typing "Laval" or "Aix-en-Provence" still suggests the right one.

Each entry's ``label`` is what gets saved in the listing, so keep labels short
(the model fields allow 100 characters) and do not rename existing ones
lightly: old listings keep the text they were saved with.
"""

AIRPORTS = [
    # Liban
    ("BEY", "Beyrouth", "Rafic Hariri", "Liban", []),

    # France
    ("CDG", "Paris", "Charles-de-Gaulle", "France", ["Roissy", "Saclay"]),
    ("ORY", "Paris", "Orly", "France", ["Orléans", "Orsay", "Palaiseau", "Gif-sur-Yvette", "Saclay"]),
    ("BVA", "Paris", "Beauvais", "France", ["Amiens", "Compiègne"]),
    ("XCR", "Paris", "Vatry", "France", ["Reims", "Troyes", "Châlons"]),
    ("LYS", "Lyon", "Saint-Exupéry", "France", ["Valence", "Dijon"]),
    ("EBU", "Saint-Étienne", "Loire", "France", []),
    ("MRS", "Marseille", "Provence", "France", ["Aix-en-Provence", "Avignon", "Sud"]),
    ("NCE", "Nice", "Côte d'Azur", "France", ["Antibes", "Cannes", "Monaco", "Sud"]),
    ("TLS", "Toulouse", "Blagnac", "France", ["Sud"]),
    ("BOD", "Bordeaux", "Mérignac", "France", []),
    ("NTE", "Nantes", "Atlantique", "France", ["Angers", "Le Mans"]),
    ("LIL", "Lille", "Lesquin", "France", ["Lens", "Valenciennes"]),
    ("SXB", "Strasbourg", "Entzheim", "France", []),
    ("MPL", "Montpellier", "Méditerranée", "France", ["Nîmes", "Sud"]),
    ("FNI", "Nîmes", "Garons", "France", []),
    ("PGF", "Perpignan", "Rivesaltes", "France", ["Sud"]),
    ("BSL", "Bâle-Mulhouse", "EuroAirport", "France", ["Mulhouse", "Belfort", "Montbéliard", "Basel"]),
    ("DLE", "Dole", "Jura", "France", ["Dijon", "Besançon"]),
    ("GNB", "Grenoble", "Alpes-Isère", "France", []),
    ("CMF", "Chambéry", "Savoie", "France", []),
    ("ETZ", "Metz-Nancy", "Lorraine", "France", ["Metz", "Nancy", "Lorraine"]),
    ("RNS", "Rennes", "Saint-Jacques", "France", []),
    ("BES", "Brest", "Bretagne", "France", []),
    ("CFR", "Caen", "Carpiquet", "France", ["Normandie"]),
    ("URO", "Rouen", "Vallée de Seine", "France", ["Normandie"]),
    ("LEH", "Le Havre", "Octeville", "France", ["Normandie"]),
    ("CFE", "Clermont-Ferrand", "Auvergne", "France", ["Clermont"]),
    ("LIG", "Limoges", "Bellegarde", "France", []),
    ("PIS", "Poitiers", "Biard", "France", []),
    ("TUF", "Tours", "Val de Loire", "France", []),

    # Suisse (proche d'Annecy)
    ("GVA", "Genève", "Cointrin", "Suisse", ["Annecy", "Geneva"]),

    # Allemagne
    ("DTM", "Dortmund", "Dortmund", "Allemagne", []),
    ("MUC", "Munich", "Franz-Josef-Strauss", "Allemagne", ["München"]),

    # Royaume-Uni
    ("LHR", "Londres", "Heathrow", "Royaume-Uni", ["London", "Angleterre"]),
    ("LGW", "Londres", "Gatwick", "Royaume-Uni", ["London", "Angleterre"]),
    ("MAN", "Manchester", "Manchester", "Royaume-Uni", ["Angleterre"]),
    ("EMA", "Nottingham", "East Midlands", "Royaume-Uni", ["Angleterre"]),

    # Belgique, Pays-Bas, Luxembourg
    ("BRU", "Bruxelles", "Zaventem", "Belgique", ["Brussels", "Liège"]),
    ("LGG", "Liège", "Bierset", "Belgique", []),
    ("AMS", "Amsterdam", "Schiphol", "Pays-Bas", []),
    ("LUX", "Luxembourg", "Findel", "Luxembourg", []),

    # Espagne, Portugal
    ("MAD", "Madrid", "Barajas", "Espagne", []),
    ("BCN", "Barcelone", "El Prat", "Espagne", ["Barcelona"]),
    ("AGP", "Málaga", "Costa del Sol", "Espagne", ["Andalousie", "Malaga"]),
    ("SVQ", "Séville", "San Pablo", "Espagne", ["Andalousie", "Sevilla"]),
    ("LIS", "Lisbonne", "Humberto Delgado", "Portugal", ["Lisboa"]),
    ("OPO", "Porto", "Francisco Sá Carneiro", "Portugal", []),

    # Italie
    ("FCO", "Rome", "Fiumicino", "Italie", ["Roma"]),
    ("MXP", "Milan", "Malpensa", "Italie", ["Milano"]),
    ("TRN", "Turin", "Caselle", "Italie", ["Torino"]),
    ("GOA", "Gênes", "Cristoforo Colombo", "Italie", ["Genoa", "Genova"]),
    ("VCE", "Venise", "Marco Polo", "Italie", ["Venezia", "Padoue", "Padova"]),

    # Europe de l'Est, Turquie, Chypre
    ("EVN", "Erevan", "Zvartnots", "Arménie", ["Yerevan"]),
    ("IST", "Istanbul", "Istanbul", "Turquie", []),
    ("SAW", "Istanbul", "Sabiha Gökçen", "Turquie", []),
    ("ESB", "Ankara", "Esenboğa", "Turquie", []),
    ("AYT", "Antalya", "Antalya", "Turquie", []),
    ("ADB", "Izmir", "Adnan-Menderes", "Turquie", ["İzmir", "Smyrne"]),
    ("COV", "Adana", "Çukurova", "Turquie", ["Mersin", "Tarse"]),
    ("LCA", "Larnaca", "Larnaca", "Chypre", ["Nicosie", "Nicosia"]),
    ("PFO", "Paphos", "Paphos", "Chypre", ["Limassol"]),

    # Moyen-Orient, Golfe
    ("AMM", "Amman", "Queen Alia", "Jordanie", ["Jordan"]),
    ("AQJ", "Aqaba", "Roi-Hussein", "Jordanie", ["Jordan", "Pétra", "Petra", "Wadi Rum"]),
    ("DAM", "Damas", "Damas", "Syrie", ["Damascus", "Syria"]),
    ("ALP", "Alep", "Alep", "Syrie", ["Aleppo", "Syria"]),
    ("BGW", "Bagdad", "Bagdad", "Irak", ["Baghdad", "Iraq"]),
    ("EBL", "Erbil", "Erbil", "Irak", ["Arbil", "Kurdistan", "Iraq"]),
    ("BSR", "Bassora", "Bassora", "Irak", ["Basra", "Iraq"]),
    ("NJF", "Nadjaf", "Nadjaf", "Irak", ["Najaf", "Kerbala", "Karbala", "Iraq"]),
    ("CAI", "Le Caire", "Le Caire", "Égypte", ["Cairo"]),
    ("SPX", "Le Caire", "Sphinx", "Égypte", ["Cairo", "Gizeh", "Giza", "Egypt"]),
    ("HBE", "Alexandrie", "Borg El Arab", "Égypte", ["Alexandria", "Egypt"]),
    ("HRG", "Hurghada", "Hurghada", "Égypte", ["Hourghada", "El Gouna", "Egypt"]),
    ("SSH", "Charm el-Cheikh", "Charm el-Cheikh", "Égypte", ["Sharm el-Sheikh", "Sinaï", "Sinai", "Egypt"]),
    ("LXR", "Louxor", "Louxor", "Égypte", ["Luxor", "Egypt"]),
    ("ASW", "Assouan", "Assouan", "Égypte", ["Aswan", "Egypt"]),
    ("DXB", "Dubaï", "Dubaï", "Émirats arabes unis", ["Dubai", "UAE"]),
    ("DWC", "Dubaï", "Al Maktoum", "Émirats arabes unis", ["Dubai", "Jebel Ali", "UAE"]),
    ("AUH", "Abou Dabi", "Zayed", "Émirats arabes unis", ["Abu Dhabi", "Al Ain", "UAE"]),
    ("SHJ", "Charjah", "Charjah", "Émirats arabes unis", ["Sharjah", "Ajman", "UAE"]),
    ("DOH", "Doha", "Hamad", "Qatar", []),
    ("KWI", "Koweït", "Koweït", "Koweït", ["Kuwait"]),
    ("BAH", "Manama", "Bahreïn", "Bahreïn", ["Bahrain"]),
    ("MCT", "Mascate", "Mascate", "Oman", ["Muscat"]),
    ("SLL", "Salalah", "Salalah", "Oman", []),
    ("RUH", "Riyad", "Roi-Khaled", "Arabie saoudite", ["Riyadh"]),
    ("JED", "Djeddah", "Roi-Abdelaziz", "Arabie saoudite", ["Jeddah"]),
    ("DMM", "Dammam", "Roi-Fahd", "Arabie saoudite", ["Khobar", "Al Khobar", "Dhahran", "Saudi"]),
    ("MED", "Médine", "Prince-Mohammed", "Arabie saoudite", ["Medina", "Madinah", "Saudi"]),

    # Afrique du Nord
    ("CMN", "Casablanca", "Mohammed-V", "Maroc", ["Morocco"]),
    ("RAK", "Marrakech", "Ménara", "Maroc", ["Marrakesh", "Morocco"]),
    ("RBA", "Rabat", "Salé", "Maroc", ["Morocco"]),
    ("ALG", "Alger", "Houari-Boumédiène", "Algérie", ["Algiers", "Algeria"]),
    ("ORN", "Oran", "Ahmed-Ben-Bella", "Algérie", ["Algeria"]),
    ("TUN", "Tunis", "Carthage", "Tunisie", ["Tunisia"]),
    ("MJI", "Tripoli", "Mitiga", "Libye", ["Libya"]),

    # Afrique
    ("ABJ", "Abidjan", "Félix-Houphouët-Boigny", "Côte d'Ivoire", []),
    ("ACC", "Accra", "Kotoka", "Ghana", []),
    ("JNB", "Johannesburg", "O. R. Tambo", "Afrique du Sud", []),

    # Amériques
    ("YUL", "Montréal", "Trudeau", "Canada", ["Montreal", "Laval"]),
    ("YVR", "Vancouver", "Vancouver", "Canada", []),
    ("JFK", "New York", "John F. Kennedy", "États-Unis", ["USA"]),
    ("EWR", "New York", "Newark", "États-Unis", ["USA"]),
    ("LAX", "Los Angeles", "Los Angeles", "États-Unis", ["USA"]),
    ("SEA", "Seattle", "Seattle-Tacoma", "États-Unis", ["Washington", "USA"]),
    ("MEX", "Mexico", "Benito Juárez", "Mexique", ["Mexico City"]),
    ("LIM", "Lima", "Jorge Chávez", "Pérou", ["Peru"]),
    ("EZE", "Buenos Aires", "Ezeiza", "Argentine", ["Argentina"]),
    ("POA", "Porto Alegre", "Salgado Filho", "Brésil", ["Brasil"]),

    # Asie, Océanie
    ("NRT", "Tokyo", "Narita", "Japon", ["Japan"]),
    ("HND", "Tokyo", "Haneda", "Japon", ["Japan"]),
    ("SYD", "Sydney", "Kingsford Smith", "Australie", ["Australia"]),
]


def airport_label(code, city, name):
    if name == city:
        return f"{city} ({code})"
    return f"{city} – {name} ({code})"


def airport_choices():
    """The airport list as plain dicts, ready for json_script."""
    return [
        {
            "code": code,
            "label": airport_label(code, city, name),
            "city": city,
            "country": country,
            "aliases": aliases,
        }
        for code, city, name, country, aliases in AIRPORTS
    ]


_CITY_BY_LABEL = {
    airport_label(code, city, name).casefold(): city
    for code, city, name, _country, _aliases in AIRPORTS
}


def airport_search_term(value):
    """What a listing filter searches for.

    Picking an airport in the filter searches its city, so "Lyon – Saint-
    Exupéry (LYS)" also finds older listings that just say "Lyon". Anything
    else is searched as typed.
    """
    value = (value or "").strip()
    return _CITY_BY_LABEL.get(value.casefold(), value)
