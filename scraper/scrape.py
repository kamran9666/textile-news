"""প্রতি ১৫ মিনিটে চলে: খবর জমায়, news.json বানায়, নতুন দরকারি খবরে OneSignal দিয়ে নোটিফিকেশন পাঠায়।"""
import calendar, json, os, re, time
from urllib.parse import urljoin, urlparse
import feedparser, requests
from bs4 import BeautifulSoup

FEEDS = [
    ("বিটিইবি ও কারিগরি বোর্ড", "https://news.google.com/rss/search?q=site:bteb.gov.bd+OR+%22কারিগরি+শিক্ষা+বোর্ড%22+OR+%22বিটিইবি%22&hl=bn&gl=BD&ceid=BD:bn"),
    ("টেক্সটাইল ও ডিপ্লোমা", "https://news.google.com/rss/search?q=টেক্সটাইল+OR+%22ডিপ্লোমা+ইন+টেক্সটাইল%22+OR+পলিটেকনিক&hl=bn&gl=BD&ceid=BD:bn"),
    ("Daily Campus (কারিগরি)", "https://news.google.com/rss/search?q=site:thedailycampus.com+কারিগরি+OR+পলিটেকনিক+OR+ডিপ্লোমা+OR+টেক্সটাইল&hl=bn&gl=BD&ceid=BD:bn"),
    ("Textile Today", "https://www.textiletoday.com.bd/feed/"),
    ("Apparel Resources", "https://apparelresources.com/feed/"),
    ("Sourcing Journal", "https://sourcingjournal.com/feed/"),
    ("Innovation in Textiles", "https://www.innovationintextiles.com/feed/"),
    ("Textile Value Chain", "https://textilevaluechain.in/feed/"),
]

PAGES = [
    ("বিটিইবি (নোটিশ)", "https://bteb.gov.bd/"),
    ("কারিগরি শিক্ষা অধিদপ্তর", "https://techedu.gov.bd/"),
    ("বস্ত্র ও পাট মন্ত্রণালয়", "https://motj.gov.bd/"),
    ("বস্ত্র অধিদপ্তর", "https://dot.gov.bd/"),
]

NOTIFY = re.compile(
    r"diploma|polytechnic|textile|btebs?\b|ডিপ্লোমা|পলিটেকনিক|টেক্সটাইল|বস্ত্র|তাঁত|কারিগরি|বিটিইবি|পাট",
    re.I,
)

JUNK = re.compile(
    r"email\s*protected|cdn-cgi|prep\.thedailycampus|স্বায়ত্তশাসিত|সকল\s*নোটিশ|আরও\s*দেখুন|বিস্তারিত|হোম\s*পেজ|যোগাযোগ|গ্যালারি|লগইন|সাবস্ক্রাইব",
    re.I,
)

OUT = os.path.join(os.path.dirname(__file__), "..", "news.json")
HDR = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
}
NOW = int(time.time() * 1000)


def is_clean(title, link):
    t = (title or "").strip()
    if len(t) < 20 or len(t.split()) < 3:
        return False
    if JUNK.search(t) or JUNK.search(link or ""):
        return False
    return True


def get(url):
    try:
        return requests.get(url, headers=HDR, timeout=30)
    except requests.exceptions.SSLError:
        return requests.get(url, headers=HDR, timeout=30, verify=False)


def from_feeds():
    out = []
    for name, url in FEEDS:
        try:
            d = feedparser.parse(get(url).content)
            is_gnews = "news.google.com" in url
            for e in d.entries[:25]:
                title = e.get("title", "").strip()
                if is_gnews and " - " in title:
                    title = title.rsplit(" - ", 1)[0].strip()
                link = e.get("link", "")
                if not is_clean(title, link):
                    continue
                t = calendar.timegm(e.published_parsed) * 1000 if e.get("published_parsed") else NOW
                img = ""
                if e.get("media_thumbnail"):
                    img = e.media_thumbnail[0].get("url", "")
                desc = "" if is_gnews else BeautifulSoup(e.get("summary", ""), "html.parser").get_text(" ", strip=True)[:220]
                out.append(dict(title=title, link=link, src=name, t=t, desc=desc, img=img))
        except Exception as ex:
            print("FEED FAIL", name, ex)
    return out


def from_pages():
    out = []
    for name, url in PAGES:
        try:
            soup = BeautifulSoup(get(url).content, "html.parser")
            for tag in soup(["nav", "header", "footer", "aside", "script", "style"]):
                tag.decompose()
            notice_box = soup.select_one("#notice-board, .notice-board") or soup
            host = urlparse(url).netloc.replace("www.", "")
            seen = set()
            for a in notice_box.find_all("a", href=True):
                text = a.get_text(" ", strip=True)
                href = a["href"]
                if href.startswith(("#", "javascript", "mailto", "tel")):
                    continue
                link = urljoin(url, href)
                if host not in urlparse(link).netloc or link in seen or link.rstrip("/") == url.rstrip("/"):
                    continue
                if not any(k in link.lower() for k in ("/notices/", "/news/", "/office_order/", ".pdf")):
                    continue
                if not is_clean(text, link):
                    continue
                seen.add(link)
                out.append(dict(title=text, link=link, src=name, t=NOW, desc="", img=""))
        except Exception as ex:
            print("PAGE FAIL", name, ex)
    return out


def push(items):
    app_id, key = os.getenv("ONESIGNAL_APP_ID"), os.getenv("ONESIGNAL_API_KEY")
    if not (app_id and key) or not items:
        return
    for it in items[:5]:
        r = requests.post(
            "https://api.onesignal.com/notifications?c=push",
            headers={"Authorization": "Key " + key, "Content-Type": "application/json"},
            json={
                "app_id": app_id,
                "included_segments": ["Subscribed Users"],
                "headings": {"en": it["src"]},
                "contents": {"en": it["title"]},
                "url": it["link"],
            },
        )
        print("PUSH", r.status_code, it["title"][:50])
    if len(items) > 5:
        requests.post(
            "https://api.onesignal.com/notifications?c=push",
            headers={"Authorization": "Key " + key, "Content-Type": "application/json"},
            json={
                "app_id": app_id,
                "included_segments": ["Subscribed Users"],
                "contents": {"en": f"আরও {len(items)-5}টি নতুন খবর এসেছে"},
            },
        )


def main():
    first_run = not os.path.exists(OUT)
    raw_old = [] if first_run else json.load(open(OUT, encoding="utf-8"))
    old = {i["link"]: i for i in raw_old if is_clean(i.get("title", ""), i.get("link", ""))}
    fresh = []
    for it in from_feeds() + from_pages():
        if it["link"] in old:
            continue
        old[it["link"]] = it
        fresh.append(it)
    items = sorted(old.values(), key=lambda i: i["t"], reverse=True)[:400]
    json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print("new:", len(fresh), "total:", len(items))
    if not first_run and len(old) > len(fresh):
        push([i for i in fresh if NOTIFY.search(i["title"] + " " + i["desc"])])


main()
