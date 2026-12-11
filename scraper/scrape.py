"""ঘন ঘন চলে: ৭ দিনের খবর অ্যাপে রাখে। পুশ যায় শুধু আগে কখনো না-দেখা লিংকে (seen.json ভিত্তিক)।"""
import calendar, datetime, json, os, re, time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
import feedparser, requests, urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

try:
    import firebase_admin
    from firebase_admin import credentials, messaging
except ImportError:
    firebase_admin = None

FEEDS = [
    ("বিটিইবি ও কারিগরি বোর্ড", "https://news.google.com/rss/search?q=(site:bteb.gov.bd+OR+%22কারিগরি+শিক্ষা+বোর্ড%22+OR+%22বিটিইবি%22)+when:1d&hl=bn&gl=BD&ceid=BD:bn"),
    ("শিক্ষক নিবন্ধন (NTRCA ও কারিগরি)", "https://news.google.com/rss/search?q=(NTRCA+OR+%22শিক্ষক+নিবন্ধন%22+OR+%22ট্রেড+ইনস্ট্রাক্টর%22+OR+%22জুনিয়র+ইনস্ট্রাক্টর%22)+(কারিগরি+OR+টেক্সটাইল+OR+ডিপ্লোমা+OR+পলিটেকনিক+OR+বিজ্ঞপ্তি+OR+ফলাফল)+when:1d&hl=bn&gl=BD&ceid=BD:bn"),
    ("ডিফেন্স, পুলিশ ও বাহিনী নিয়োগ", "https://news.google.com/rss/search?q=(%22বাংলাদেশ+সেনাবাহিনী%22+OR+%22সৈনিক+নিয়োগ%22+OR+%22বাংলাদেশ+নৌবাহিনী%22+OR+%22বিমান+বাহিনী%22+OR+%22পুলিশ+নিয়োগ%22+OR+%22বিজিবি+নিয়োগ%22+OR+%22ফায়ার+সার্ভিস%22)+(%22নিয়োগ+বিজ্ঞপ্তি%22+OR+সার্কুলার+OR+ডিপ্লোমা+OR+পাইলট)+when:1d&hl=bn&gl=BD&ceid=BD:bn"),
    ("ডিপ্লোমা ও টেক্সটাইল ভর্তি", "https://news.google.com/rss/search?q=(%22ডিপ্লোমা+ভর্তি%22+OR+%22পলিটেকনিক+ভর্তি%22+OR+%22টেক্সটাইল+ভর্তি%22+OR+%22বুটেক্স+ভর্তি%22+OR+%22ডুয়েট+ভর্তি%22+OR+btebadmission+OR+NTEC)+(%22ভর্তি+বিজ্ঞপ্তি%22+OR+আবেদন+OR+মেধাতালিকা+OR+ফলাফল)+when:1d&hl=bn&gl=BD&ceid=BD:bn"),
    ("Bdjobs (টেক্সটাইল ও গার্মেন্টস)", "https://news.google.com/rss/search?q=site:jobs.bdjobs.com+(textile+OR+garments+OR+dyeing+OR+spinning+OR+merchandising+OR+knit+OR+woven+OR+rmg)+when:1d&hl=en&gl=BD&ceid=BD:en"),
    ("LinkedIn Jobs (Textile & RMG)", "https://news.google.com/rss/search?q=site:linkedin.com/jobs+(textile+OR+garments+OR+%22wet+processing%22+OR+dyeing+OR+merchandising+OR+rmg)+Bangladesh+when:1d&hl=en&gl=BD&ceid=BD:en"),
    ("টেক্সটাইল ও কারিগরি চাকরি", "https://news.google.com/rss/search?q=(%22টেক্সটাইল%22+OR+%22গার্মেন্টস%22+OR+%22ডাইং%22+OR+%22স্পিনিং%22+OR+%22বস্ত্র+মন্ত্রণালয়%22+OR+%22বস্ত্র+অধিদপ্তর%22+OR+%22উপ-সহকারী+প্রকৌশলী%22)+(%22নিয়োগ+বিজ্ঞপ্তি%22+OR+চাকরি+OR+সার্কুলার)+when:1d&hl=bn&gl=BD&ceid=BD:bn"),
    ("Skill.jobs ও RMG জবস", "https://news.google.com/rss/search?q=(site:skill.jobs+OR+site:shomvob.com)+(textile+OR+garments+OR+merchandising+OR+production)+when:1d&hl=en&gl=BD&ceid=BD:en"),
    ("Textile Today (Jobs)", "https://www.textiletoday.com.bd/category/jobs/feed/"),
    ("টেক্সটাইল ইন্টার্নশিপ ও ট্রেইনি", "https://news.google.com/rss/search?q=(%22textile+internship%22+OR+%22industrial+attachment%22+OR+%22trainee+textile%22+OR+%22garments+internship%22+OR+%22ইন্টার্নশিপ%22+OR+%22ইন্ডাস্ট্রিয়াল+অ্যাটাচমেন্ট%22)+(textile+OR+garments+OR+টেক্সটাইল+OR+গার্মেন্টস)+when:1d&hl=bn&gl=BD&ceid=BD:bn"),
    ("টেক্সটাইল ও গাইডলাইন", "https://news.google.com/rss/search?q=(textile+OR+garments+OR+%22wet+processing%22+OR+merchandising+OR+টেক্সটাইল+OR+গার্মেন্টস)+(guideline+OR+career+OR+গাইডলাইন+OR+ক্যারিয়ার+OR+প্রস্তুতি)+when:1d&hl=bn&gl=BD&ceid=BD:bn"),
    ("Daily Campus (কারিগরি ও ভর্তি)", "https://news.google.com/rss/search?q=site:thedailycampus.com+(কারিগরি+OR+পলিটেকনিক+OR+ডিপ্লোমা+OR+টেক্সটাইল+OR+বুটেক্স+OR+ডুয়েট+OR+নিবন্ধন)+when:1d&hl=bn&gl=BD&ceid=BD:bn"),
    ("জাতীয় অর্থনীতি ও ক্যাম্পাস", "https://news.google.com/rss/search?q=(site:tbsnews.net+OR+site:bonikbarta.net+OR+site:dhakapost.com+OR+site:jagonews24.com)+(গার্মেন্টস+OR+তৈরি+পোশাক+OR+টেক্সটাইল+OR+পলিটেকনিক+OR+রপ্তানি)+when:1d&hl=bn&gl=BD&ceid=BD:bn"),
    ("গার্মেন্টস ও রপ্তানি সংগঠন", "https://news.google.com/rss/search?q=(BGMEA+OR+BKMEA+OR+BTMA+OR+বিজিএমইএ+OR+বিকেএমইএ+OR+বিটিএমএ)+when:1d&hl=bn&gl=BD&ceid=BD:bn"),
    ("Textile Today", "https://www.textiletoday.com.bd/feed/"),
    ("Textile Focus", "https://textilefocus.com/feed/"),
    ("RMG Bangladesh", "https://rmgbd.net/feed/"),
    ("Textile Learner (গাইডলাইন)", "https://textilelearner.net/feed/"),
    ("Apparel Resources", "https://apparelresources.com/feed/"),
    ("Fibre2Fashion", "https://www.fibre2fashion.com/rss/news.xml"),
    ("Ecotextile News", "https://www.ecotextile.com/feed/"),
    ("Sourcing Journal", "https://sourcingjournal.com/feed/"),
]

PAGES = [
    ("NTRCA (শিক্ষক নিবন্ধন)", "https://ntrca.gov.bd/"),
    ("বাংলাদেশ সেনাবাহিনী (Join Army)", "https://joinbangladesharmy.army.mil.bd/"),
    ("বাংলাদেশ নৌবাহিনী (Join Navy)", "https://joinnavy.navy.mil.bd/"),
    ("বাংলাদেশ বিমান বাহিনী (Air Force)", "https://joinairforce.baf.mil.bd/"),
    ("বাংলাদেশ পুলিশ (নিয়োগ)", "https://www.police.gov.bd/"),
    ("বর্ডার গার্ড বাংলাদেশ (BGB)", "https://www.bgb.gov.bd/"),
    ("বাংলাদেশ ফায়ার সার্ভিস", "http://www.fireservice.gov.bd/"),
    ("Bdjobs (Garments/Textile)", "https://jobs.bdjobs.com/jobsearch.asp?fcatId=12"),
    ("বিটিইবি (নোটিশ)", "https://bteb.gov.bd/"),
    ("বিটিইবি অ্যাডমিশন (ভর্তি)", "http://btebadmission.gov.bd/"),
    ("কারিগরি শিক্ষা অধিদপ্তর", "https://techedu.gov.bd/"),
    ("বস্ত্র ও পাট মন্ত্রণালয়", "https://motj.gov.bd/"),
    ("বস্ত্র অধিদপ্তর (ভর্তি ও নিয়োগ)", "https://dot.gov.bd/"),
    ("NTEC (নোয়াখালী টেক্সটাইল কলেজ)", "https://ntec.gov.bd/"),
    ("CTEC (চট্টগ্রাম টেক্সটাইল কলেজ)", "https://ctec.gov.bd/"),
    ("PTEC (পাবনা টেক্সটাইল কলেজ)", "https://ptec.gov.bd/"),
    ("BTEC (টাঙ্গাইল টেক্সটাইল কলেজ)", "https://btec.gov.bd/"),
    ("JTEC (ঝিনাইদহ টেক্সটাইল কলেজ)", "https://jtec.gov.bd/"),
    ("DWMTEC (রংপুর টেক্সটাইল কলেজ)", "https://dwmtec.gov.bd/"),
    ("SRTEC (গোপালগঞ্জ টেক্সটাইল কলেজ)", "https://srtec.gov.bd/"),
    ("DUET (ডুয়েট নোটিশ)", "https://www.duet.ac.bd/"),
    ("BUTEX (বুটেক্স নোটিশ)", "https://www.butex.edu.bd/"),
    ("BGMEA (বিজিএমইএ)", "https://www.bgmea.com.bd/"),
    ("BKMEA (বিকেএমইএ)", "https://bkmea.com/"),
    ("BTMA (বিটিএমএ)", "https://btmabazar.com/"),
    ("পাটকল করপোরেশন (BJMC)", "https://bjmc.gov.bd/"),
    ("পাট অধিদপ্তর", "https://dgjute.gov.bd/"),
    ("বাংলাদেশ তাঁত বোর্ড", "https://bhb.gov.bd/"),
    ("রেশম উন্নয়ন বোর্ড", "https://bsb.gov.bd/"),
]

GENERAL_NEWS_SOURCES = {
    "Daily Campus (কারিগরি ও ভর্তি)",
    "জাতীয় অর্থনীতি ও ক্যাম্পাস",
}

NOTIFY = re.compile(
    r"diploma|polytechnic|textile|btebs?\b|duet|butex|ntec|ctec|ptec|btec|jtec|dwmtec|srtec|bgmea|bkmea|btma|"
    r"bdjobs|ntrca|nibondhon|instructor|army|navy|air\s*force|sainik|police|bgb|ansar|fire\s*service|pilot|"
    r"admission|merit|circular|recruitment|vacancy|job|internship|intern|attachment|trainee|"
    r"dyeing|wet\s*processing|spinning|merchandising|engineer|sub-assistant|garments|rmg|apparel|fashion|"
    r"ডিপ্লোমা|পলিটেকনিক|টেক্সটাইল|বস্ত্র|তাঁত|কারিগরি|বিটিইবি|পাট|রেশম|ডুয়েট|বুটেক্স|নোয়াখালী টেক্সটাইল|"
    r"নিবন্ধন|ইনস্ট্রাক্টর|ট্রেড|সেনাবাহিনী|সৈনিক|নৌবাহিনী|বিমান\s*বাহিনী|পাইলট|পুলিশ|বিজিবি|আনসার|ফায়ার\s*সার্ভিস|"
    r"ভর্তি|আবেদন|মেধাতালিকা|ফলাফল|রেজাল্ট|নিয়োগ|সার্কুলার|চাকরি|উপ-সহকারী|প্রকৌশলী|ডাইং|স্পিনিং|মার্চেন্ডাইজিং|"
    r"ইন্টার্নশিপ|অ্যাটাচমেন্ট|ট্রেইনি|গার্মেন্টস|তৈরি\s*পোশাক|রপ্তানি",
    re.I,
)

JUNK = re.compile(
    r"email\s*protected|cdn-cgi|prep\.thedailycampus|স্বায়ত্তশাসিত|সকল\s*নোটিশ|আরও\s*দেখুন|বিস্তারিত|হোম\s*পেজ|যোগাযোগ|গ্যালারি|লগইন|সাবস্ক্রাইব|"
    r"about\s*us|contact\s*us|privacy\s*policy|sign\s*in|create\s*account|forgot\s*password|apply\s*online|view\s*all",
    re.I,
)

SESSION_RE = re.compile(r"202[567][-–/](202[678]|2[678])|২০২[৫৬৭][-–/](২০২[৬৭৮]|২[৬৭৮])")
OLD_YEAR_RE = re.compile(r"\b20(1[0-9]|2[0-5])\b|২০(১[০-৯]|২[০-৫])")

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

MONTH_MAP = {
    "jan": 1, "january": 1, "জানুয়ারি": 1, "জানুয়ারি": 1,
    "feb": 2, "february": 2, "ফেব্রুয়ারি": 2, "ফেব্রুয়ারি": 2,
    "mar": 3, "march": 3, "মার্চ": 3,
    "apr": 4, "april": 4, "এপ্রিল": 4,
    "may": 5, "মে": 5,
    "jun": 6, "june": 6, "জুন": 6,
    "jul": 7, "july": 7, "জুলাই": 7,
    "aug": 8, "august": 8, "আগস্ট": 8,
    "sep": 9, "sept": 9, "september": 9, "সেপ্টেম্বর": 9,
    "oct": 10, "october": 10, "অক্টোবর": 10,
    "nov": 11, "november": 11, "নভেম্বর": 11,
    "dec": 12, "december": 12, "ডিসেম্বর": 12,
}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE_DIR, "..", "news.json")
SEEN_FILE = os.path.join(BASE_DIR, "..", "seen.json")

HDR = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
}

BD_TZ = datetime.timezone(datetime.timedelta(hours=6))
NOW = int(time.time() * 1000)
HOUR = 60 * 60 * 1000
CUTOFF = NOW - 7 * 24 * HOUR       # অ্যাপে ৭ দিনের খবর থাকবে (শুধু দেখার জন্য)
PUSH_CUTOFF = NOW - 24 * HOUR      # নিরাপত্তা বেড়া: তারিখ ২৪ ঘণ্টার বেশি পুরোনো হলে পুশ নয়
TIMEOUT = 10
SEEN_LIMIT = 20000


def bn_to_en(txt):
    return (txt or "").translate(BN_DIGITS)


def norm_url(url):
    try:
        p = urlparse((url or "").strip())
        if not p.scheme or not p.netloc:
            return (url or "").strip()
        clean_q = [
            (k, v)
            for k, v in parse_qsl(p.query, keep_blank_values=True)
            if not k.lower().startswith(("utm_", "fbclid", "gclid", "ref"))
        ]
        path = p.path.rstrip("/") or "/"
        return urlunparse(("https", p.netloc.lower(), path, "", urlencode(clean_q), ""))
    except Exception:
        return (url or "").strip()


def make_ts(y, mo, d, hh=None, mm=None, ss=0, tz=BD_TZ):
    try:
        if not (2000 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31):
            return None
        if hh is not None and mm is not None:
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                return None
            dt = datetime.datetime(y, mo, d, hh, mm, ss, tzinfo=tz)
            ts = int(dt.timestamp() * 1000)
            return NOW if ts > NOW else ts

        now_bd = datetime.datetime.now(BD_TZ)
        today = now_bd.date()
        target_date = datetime.date(y, mo, d)
        if target_date == today:
            return NOW
        if target_date == today - datetime.timedelta(days=1):
            dt = datetime.datetime(y, mo, d, 23, 59, 59, tzinfo=BD_TZ)
            return int(dt.timestamp() * 1000)
        dt = datetime.datetime(y, mo, d, 12, 0, tzinfo=BD_TZ)
        ts = int(dt.timestamp() * 1000)
        return NOW if ts > NOW else ts
    except ValueError:
        return None


def parse_tz(tz_str):
    if not tz_str:
        return BD_TZ
    if tz_str.upper() == "Z":
        return datetime.timezone.utc
    m = re.match(r"^([+-])(\d{2}):?(\d{2})$", tz_str)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        hours, mins = int(m.group(2)), int(m.group(3))
        return datetime.timezone(datetime.timedelta(hours=sign * hours, minutes=sign * mins))
    return BD_TZ


def parse_text_date(txt):
    if not txt:
        return None
    s = bn_to_en(txt)

    m = re.search(
        r"(?<!\d)(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})[T\s](\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?",
        s,
    )
    if m:
        ts = make_ts(
            int(m.group(1)), int(m.group(2)), int(m.group(3)),
            int(m.group(4)), int(m.group(5)), int(m.group(6) or 0),
            parse_tz(m.group(7)),
        )
        if ts:
            return ts

    m = re.search(r"(?<!\d)(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)", s)
    if m:
        ts = make_ts(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if ts:
            return ts

    m = re.search(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})(?!\d)", s)
    if m:
        ts = make_ts(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if ts:
            return ts

    m = re.search(
        r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?[\s,.-]+([A-Za-z]+|জানুয়ারি|জানুয়ারি|ফেব্রুয়ারি|ফেব্রুয়ারি|মার্চ|এপ্রিল|মে|জুন|জুলাই|আগস্ট|সেপ্টেম্বর|অক্টোবর|নভেম্বর|ডিসেম্বর)[\s,.-]+(20\d{2})(?!\d)",
        s,
        re.I,
    )
    if m:
        mo = MONTH_MAP.get(m.group(2).lower())
        if mo:
            ts = make_ts(int(m.group(3)), mo, int(m.group(1)))
            if ts:
                return ts

    m = re.search(
        r"([A-Za-z]+|জানুয়ারি|জানুয়ারি|ফেব্রুয়ারি|ফেব্রুয়ারি|মার্চ|এপ্রিল|মে|জুন|জুলাই|আগস্ট|সেপ্টেম্বর|অক্টোবর|নভেম্বর|ডিসেম্বর)[\s,.-]+(\d{1,2})(?:st|nd|rd|th)?[\s,.-]+(20\d{2})(?!\d)",
        s,
        re.I,
    )
    if m:
        mo = MONTH_MAP.get(m.group(1).lower())
        if mo:
            ts = make_ts(int(m.group(3)), mo, int(m.group(2)))
            if ts:
                return ts

    return None


def is_clean(title, link):
    t = (title or "").strip()
    if len(t) < 12 or len(t.split()) < 2:
        return False
    combined = f"{t} {link or ''}"
    if JUNK.search(combined):
        return False
    ts = parse_text_date(combined)
    if ts and ts < CUTOFF:
        return False
    cleaned_session = SESSION_RE.sub("", combined)
    if OLD_YEAR_RE.search(cleaned_session):
        return False
    return True


def is_relevant(src, title, desc=""):
    if src in GENERAL_NEWS_SOURCES:
        return bool(NOTIFY.search(title or ""))
    return bool(NOTIFY.search(f"{title or ''} {desc or ''}"))


def extract_row_ts(tag, link=""):
    ts = parse_text_date(link)
    if ts:
        return ts, True
    ts = parse_text_date(tag.get_text(" ", strip=True))
    if ts:
        return ts, True
    row = tag.find_parent(["tr", "li", "article"])
    if not row:
        cand = tag.find_parent(["div", "p", "td"])
        if cand and len(cand.get_text(" ", strip=True)) <= 450:
            row = cand
    if row:
        ts = parse_text_date(row.get_text(" ", strip=True))
        if ts:
            return ts, True
    return NOW, False  # তারিখ নেই: "প্রথম দেখার সময়" ধরা হবে


def get(url):
    try:
        return requests.get(url, headers=HDR, timeout=TIMEOUT, verify=False)
    except Exception:
        if url.startswith("https://"):
            return requests.get("http://" + url[8:], headers=HDR, timeout=TIMEOUT, verify=False)
        raise


def fetch_feed(item):
    name, url = item
    out = []
    try:
        d = feedparser.parse(get(url).content)
        is_gnews = "news.google.com" in url
        for e in d.entries[:20]:
            title = re.sub(r"\s+", " ", e.get("title", "")).strip()
            if is_gnews and " - " in title:
                title = title.rsplit(" - ", 1)[0].strip()
            link = e.get("link", "")
            if not is_clean(title, link):
                continue
            parsed_dt = e.get("published_parsed") or e.get("updated_parsed")
            if parsed_dt:
                t = min(calendar.timegm(parsed_dt) * 1000, NOW)
                has_date = True
            else:
                ts_txt = parse_text_date(e.get("published", "") or e.get("updated", "") or title)
                if ts_txt:
                    t, has_date = ts_txt, True
                else:
                    t, has_date = NOW, False
            if has_date and t < CUTOFF:
                continue
            img = ""
            if e.get("media_thumbnail"):
                img = e.media_thumbnail[0].get("url", "")
            desc = "" if is_gnews else BeautifulSoup(e.get("summary", ""), "html.parser").get_text(" ", strip=True)[:220]
            if not is_relevant(name, title, desc):
                continue
            out.append(dict(title=title, link=link, src=name, t=t, desc=desc, img=img, has_date=has_date))
    except Exception as ex:
        print("FEED FAIL", name, ex)
    return out


def fetch_page(item):
    name, url = item
    out = []
    try:
        soup = BeautifulSoup(get(url).content, "html.parser")
        # aside আর মোছা হয় না: অনেক সরকারি সাইটে নোটিশ sidebar-এ থাকে
        for tag in soup(["nav", "header", "footer", "script", "style"]):
            tag.decompose()
        notice_box = soup.select_one("#notice-board, .notice-board, .notice, .notices, marquee")
        container = notice_box or soup
        host = urlparse(url).netloc.replace("www.", "")
        seen = set()
        for a in container.find_all("a", href=True):
            text = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
            href = a["href"]
            if href.startswith(("#", "javascript", "mailto", "tel")):
                continue
            link = urljoin(url, href)
            nlink = norm_url(link)
            if host not in urlparse(link).netloc or nlink in seen or link.rstrip("/") == url.rstrip("/"):
                continue
            if not notice_box and not any(
                k in link.lower()
                for k in (
                    "jobdetails", "/site/notices", "/site/view", "/notice", "/news", "/office_order",
                    "/admission", "/circular", "/press", "/career", "/job", "/recruitment", "/intern",
                    "/soldier", "/sailor", "/airmen", "/officer", "/join", ".pdf"
                )
            ):
                continue
            if not is_clean(text, link) or not is_relevant(name, text):
                continue
            t, has_date = extract_row_ts(a, link)
            if has_date and t < CUTOFF:
                continue
            seen.add(nlink)
            out.append(dict(title=text, link=link, src=name, t=t, desc="", img="", has_date=has_date))
    except Exception as ex:
        print("PAGE FAIL", name, ex)
    return out


def push_firebase(items):
    sa_raw = os.getenv("FIREBASE_SERVICE_ACCOUNT")
    if not (firebase_admin and sa_raw) or not items:
        return
    try:
        if not firebase_admin._apps:
            cred = credentials.Certificate(json.loads(sa_raw))
            firebase_admin.initialize_app(cred)
        android_cfg = messaging.AndroidConfig(priority="high")
        for it in items[:5]:
            msg = messaging.Message(
                notification=messaging.Notification(title=it["src"], body=it["title"]),
                data={"url": it["link"], "title": it["src"], "body": it["title"]},
                android=android_cfg,
                topic="all",
            )
            res = messaging.send(msg)
            print("FCM PUSH", res, it["title"][:50])
        if len(items) > 5:
            messaging.send(
                messaging.Message(
                    notification=messaging.Notification(
                        title="টেক্সটাইল খবর",
                        body=f"আরও {len(items)-5}টি নতুন খবর এসেছে",
                    ),
                    android=android_cfg,
                    topic="all",
                )
            )
    except Exception as ex:
        print("FCM FAIL", ex)


def push_onesignal(items):
    app_id, key = os.getenv("ONESIGNAL_APP_ID"), os.getenv("ONESIGNAL_API_KEY")
    if not (app_id and key) or not items:
        return
    hdr = {"Authorization": "Key " + key, "Content-Type": "application/json"}
    for it in items[:5]:
        r = requests.post(
            "https://api.onesignal.com/notifications?c=push",
            headers=hdr,
            json={
                "app_id": app_id,
                "included_segments": ["Subscribed Users"],
                "headings": {"en": it["src"]},
                "contents": {"en": it["title"]},
                "url": it["link"],
            },
            timeout=20,
        )
        print("OS PUSH", r.status_code, it["title"][:50])
    if len(items) > 5:
        requests.post(
            "https://api.onesignal.com/notifications?c=push",
            headers=hdr,
            json={
                "app_id": app_id,
                "included_segments": ["Subscribed Users"],
                "contents": {"en": f"আরও {len(items)-5}টি নতুন খবর এসেছে"},
            },
            timeout=20,
        )


def push(items):
    # ডাবল পুশ এড়াতে একটাই: Firebase থাকলে Firebase, নইলে OneSignal
    if os.getenv("FIREBASE_SERVICE_ACCOUNT") and firebase_admin:
        push_firebase(items)
    else:
        push_onesignal(items)


def load_seen():
    """seen.json: {"links": [...ক্রম ঠিক রেখে...], "sources": [...যে সোর্স আগে দেখা হয়েছে...]}"""
    if not os.path.exists(SEEN_FILE):
        return None, set()
    data = json.load(open(SEEN_FILE, encoding="utf-8"))
    if isinstance(data, dict):
        return data.get("links", []), set(data.get("sources", []))
    return data, set()  # পুরোনো ফরম্যাট (শুধু লিস্ট)


def main():
    first_run = not os.path.exists(OUT)
    raw_old = [] if first_run else json.load(open(OUT, encoding="utf-8"))
    old = {
        norm_url(i["link"]): i
        for i in raw_old
        if i.get("t", 0) >= CUTOFF
        and is_clean(i.get("title", ""), i.get("link", ""))
        and is_relevant(i.get("src", ""), i.get("title", ""), i.get("desc", ""))
    }

    seen_links, known_sources = load_seen()
    silent_all = seen_links is None  # seen.json নেই: প্রথম রানে সব চুপচাপ seed
    known_sources |= {i.get("src") for i in raw_old if i.get("src")}
    seen = dict.fromkeys(norm_url(u) for u in (seen_links or []))  # insertion-ordered
    for i in raw_old:
        seen[norm_url(i["link"])] = None

    sources = FEEDS + PAGES
    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(fetch_feed, FEEDS)) + list(ex.map(fetch_page, PAGES))

    fresh = []
    for (name, _), group in zip(sources, results):
        seed = silent_all or name not in known_sources  # নতুন সোর্স: পুশ নয়
        print(f"SRC {name}: {len(group)}{' (seed)' if seed and group else ''}")
        if group:
            known_sources.add(name)
        for it in group:
            nlink = norm_url(it["link"])
            if nlink in old or nlink in seen:
                continue
            seen[nlink] = None
            has_date = it.pop("has_date", False)
            if it["t"] < CUTOFF:
                continue
            old[nlink] = it
            if seed:
                continue
            # তারিখহীন হলে "প্রথম দেখা" = নতুন; তারিখ থাকলে ২৪ ঘণ্টার বেড়া
            if not has_date or it["t"] >= PUSH_CUTOFF:
                fresh.append(it)

    items = sorted(old.values(), key=lambda i: i["t"], reverse=True)[:600]
    json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(
        {"links": list(seen)[-SEEN_LIMIT:], "sources": sorted(known_sources)},
        open(SEEN_FILE, "w", encoding="utf-8"),
        ensure_ascii=False,
    )

    fresh.sort(key=lambda i: i["t"], reverse=True)
    print("new_push:", len(fresh), "total:", len(items))
    if fresh:
        push(fresh)


main()
