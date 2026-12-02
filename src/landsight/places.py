"""Where a search looks: countries, cities and region groups, each turned into what every board needs.

Google Jobs is asked in the country's own language and has no listings in some countries; Glassdoor takes the
country's name. Both are set country by country."""

# name: (Google Jobs hl, Google Jobs gl) or None where Google Jobs returns nothing
COUNTRIES = {
    "United States": ("en", "us"), "Canada": ("en", "ca"), "Mexico": ("es", "mx"), "Brazil": ("pt", "br"),
    "United Kingdom": ("en", "uk"), "Ireland": ("en", None), "Germany": ("de", "de"), "Austria": ("de", "at"),
    "Switzerland": ("de", "ch"), "Netherlands": ("nl", "nl"), "Belgium": ("nl", "be"), "France": ("fr", "fr"),
    "Spain": ("es", "es"), "Italy": ("it", "it"), "Denmark": ("da", "dk"), "Luxembourg": None, "Portugal": None,
    "Poland": None, "Sweden": None, "Norway": None, "Finland": None, "Czech Republic": None, "Romania": None,
    "Greece": None, "Hungary": None, "Estonia": None, "Turkey": None, "Israel": None,
    "United Arab Emirates": ("en", "ae"), "Saudi Arabia": ("en", "sa"), "Qatar": ("en", "qa"), "Egypt": ("en", "eg"),
    "South Africa": ("en", "za"), "India": ("en", "in"), "Singapore": ("en", "sg"), "Japan": ("ja", "jp"), "Australia": None,
}
ALIASES = {"usa": "United States", "us": "United States", "uk": "United Kingdom", "great britain": "United Kingdom",
           "england": "United Kingdom", "czechia": "Czech Republic", "türkiye": "Turkey", "turkiye": "Turkey", "uae": "United Arab Emirates"}

EUROPE = ["United Kingdom", "Ireland", "Germany", "Austria", "Switzerland", "Netherlands", "Belgium", "Luxembourg", "France",
          "Spain", "Portugal", "Italy", "Denmark", "Sweden", "Norway", "Finland", "Poland", "Czech Republic", "Romania",
          "Greece", "Hungary", "Estonia"]
GROUPS = {
    "Europe": EUROPE,
    "EMEA": EUROPE + ["Turkey", "Israel", "United Arab Emirates", "Saudi Arabia", "Qatar", "Egypt", "South Africa"],
    "DACH": ["Germany", "Austria", "Switzerland"],
    "Nordics": ["Denmark", "Sweden", "Norway", "Finland"],
    "Benelux": ["Netherlands", "Belgium", "Luxembourg"],
    "UK and Ireland": ["United Kingdom", "Ireland"],
    "North America": ["United States", "Canada"],
    "Gulf": ["United Arab Emirates", "Saudi Arabia", "Qatar"],
    "Worldwide": ["United States", "Canada", "United Kingdom", "Ireland", "Germany", "Netherlands", "France", "Spain",
                  "Switzerland", "Poland", "Sweden", "United Arab Emirates", "India", "Singapore", "Australia"],
}


def country_of(text):
    """The country a typed place is in: the place itself, or its last comma part."""
    for part in (text, text.split(",")[-1]):
        p = part.strip()
        name = ALIASES.get(p.lower()) or next((c for c in COUNTRIES if c.lower() == p.lower()), None)
        if name:
            return name
    return None


def expand(tokens, default_country="United States"):
    """Each typed place or group as one place per board query, in order, without repeats."""
    out, seen = [], set()
    for t in tokens:
        t = t.strip()
        group = next((g for g in GROUPS if g.lower() == t.lower()), None)
        for text in GROUPS[group] if group else [t]:
            country = country_of(text) or default_country
            if text.lower() in seen:
                continue
            seen.add(text.lower())
            google = COUNTRIES.get(country)
            out.append({"location": text, "country": country, "google": {"hl": google[0], "gl": google[1]} if google else None,
                        "indeed": country == "United States"})
    return out


def label(tokens, remote):
    return ", ".join(tokens) + (", remote only" if remote else "")


def short(tokens, remote):
    """'Austin, Texas, United States; Europe' -> 'Austin and Europe, remote', for a headline."""
    names = [t.split(",")[0].strip() for t in tokens if t.strip()]
    names = names[:2] + [f"{len(names) - 2} more"] if len(names) > 3 else names
    text = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)
    return text + (", remote" if remote else "")


def for_search(s):
    """The places a saved search covers; searches from before places were typed carry one location and a country code."""
    if s.get("places"):
        return expand(s["places"])
    by_code = {v[1]: k for k, v in COUNTRIES.items() if v and v[1]}
    country = by_code.get(s.get("country") or "us", "United States")
    return expand([s.get("location") or country], default_country=country)
