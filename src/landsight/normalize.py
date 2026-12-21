"""Turn each board's way of saying pay, age, place and apply route into one shape."""

import re
from datetime import date
from urllib.parse import urlparse

HOURS_A_YEAR = {"hour": 2080, "hourly": 2080, "day": 260, "daily": 260, "week": 52, "weekly": 52, "month": 12, "monthly": 12, "year": 1, "yearly": 1, "annual": 1,
               "hr": 2080, "wk": 52, "mo": 12, "yr": 1}

ATS_HOSTS = ("greenhouse.io", "lever.co", "ashbyhq.com", "myworkdayjobs.com", "smartrecruiters.com", "icims.com", "workable.com",
             "jobvite.com", "bamboohr.com", "recruitee.com", "teamtailor.com", "breezy.hr", "rippling.com", "jobs.personio")
BOARD_HOSTS = ("indeed.", "glassdoor.", "linkedin.", "ziprecruiter.", "monster.", "dice.com", "builtin.", "wellfound.", "simplyhired.",
               "careerbuilder.", "levels.fyi", "themuse.", "otta.", "welcometothejungle.")
COMPANY_NOISE = re.compile(r"\b(inc|llc|ltd|limited|corp|corporation|co|company|gmbh|plc|sa|ag|the|group|holdings)\b\.?")
TITLE_SYNONYMS = [(r"\bsr\b\.?", "senior"), (r"\bjr\b\.?", "junior"), (r"\beng\b\.?", "engineer"), (r"\bswe\b", "software engineer"),
                  (r"\bmgr\b\.?", "manager"), (r"\bdev\b\.?", "developer"), (r"\bback[\s-]end\b", "backend"), (r"\bfront[\s-]end\b", "frontend"),
                  (r"\bfull[\s-]stack\b", "fullstack")]
WORK_MODE = re.compile(r"\(?\b(remote|hybrid|on[\s-]?site|in[\s-]office)\b\)?", re.I)
NOT_WORD = re.compile(r"[\W_\u0080-\u036f\u1e00-\u1eff]+")


def norm_company(name):
    """Letters of other scripts are words (a Japanese name doesn't vanish); Latin beyond a-z separates, as job ids always had it."""
    return NOT_WORD.sub(" ", COMPANY_NOISE.sub(" ", (name or "").lower())).strip()


def norm_title(title):
    s = (title or "").lower()
    for pattern, word in TITLE_SYNONYMS:
        s = re.sub(pattern, word, s)
    return NOT_WORD.sub(" ", WORK_MODE.sub(" ", s)).strip()


def title_tokens(title):
    return set(norm_title(title).split())


LEVEL_WORDS = {"i", "ii", "iii", "iv", "v", "1", "2", "3", "4", "5", "junior", "senior", "staff", "principal", "lead", "intern", "director", "head"}


def same_level(a, b):
    return title_tokens(a) & LEVEL_WORDS == title_tokens(b) & LEVEL_WORDS


def similar_titles(a, b):
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def annual(amount, period):
    return amount * HOURS_A_YEAR.get((period or "year").lower(), 1)


def pay_from_range(r, source, estimate=False, text=None):
    """A board's own {min, max, period, currency} as a yearly range."""
    if not r or r.get("min") is None:
        return None
    lo = annual(float(r["min"]), r.get("period"))
    hi = annual(float(r.get("max") or r["min"]), r.get("period"))
    return {"min": round(lo), "max": round(hi), "currency": r.get("currency") or "USD", "source": source, "estimate": estimate, "text": text}


PERIOD = r"(hour|hr|year|yr|month|mo|week|wk|day)\b"
PAY_TEXT = re.compile(rf"([$€£]?)\s*([\d.,]+)\s*(k)?\s*(?:/\s*{PERIOD})?\s*(?:[–-]\s*[$€£]?\s*([\d.,]+)\s*(k)?)?\s*(?:an?|per|/)\s*{PERIOD}", re.I)


def pay_from_text(text, source):
    """'110K–160K a year', '$50–$60 an hour', '$94,000 - $142,000 a year', '$60.00/hr - $75.00/hr'."""
    m = PAY_TEXT.search(text or "")
    if not m:
        return None
    sym, lo, k1, _, hi, k2, period = m.groups()

    def num(v, k):
        n = float(v.replace(",", ""))
        return n * 1000 if k else n

    low = num(lo, k1 or k2)
    high = num(hi, k2) if hi else low
    currency = {"€": "EUR", "£": "GBP"}.get(sym, "USD")
    return {"min": round(annual(low, period)), "max": round(annual(high, period)), "currency": currency, "source": source, "estimate": False, "text": text}


AGE = re.compile(r"(\d+)\+?\s*(minute|hour|day|week|month)s?\s+ago", re.I)


def days_from_text(text):
    m = AGE.search(text or "")
    if not m:
        return 0 if text and re.search(r"just posted|today", text, re.I) else None
    n, unit = int(m.group(1)), m.group(2).lower()
    return {"minute": 0, "hour": 0, "day": n, "week": 7 * n, "month": 30 * n}[unit]


def days_since(iso, today=None):
    try:
        return ((today or date.today()) - date.fromisoformat(iso[:10])).days
    except (TypeError, ValueError):
        return None


def work_mode(*texts):
    blob = " ".join(t for t in texts if t).lower()
    if re.search(r"\bhybrid\b", blob):
        return "hybrid"
    if re.search(r"\bremote\b|work from home|anywhere\b|home[ -]?office|beliebiger ort|t[ée]l[ée]travail|\bremoto\b|thuiswerk", blob):
        return "remote"
    return "onsite"


def host(url):
    return (urlparse(url or "").hostname or "").lower().removeprefix("www.")


def route_kind(url, company):
    """direct: the employer's own site; ats: its applicant tracking system; board: a big job board; aggregator: anyone else."""
    h = host(url)
    if any(a in h for a in ATS_HOSTS):
        return "ats"
    if any(b in h for b in BOARD_HOSTS):
        return "board"
    token = norm_company(company).replace(" ", "")[:8]
    if token and len(token) >= 3 and token in h.replace("-", "").replace(".", ""):
        return "direct"
    return "aggregator"
