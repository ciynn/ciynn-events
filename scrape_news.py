"""
Nuclear news for the website's News page, read from the public RSS and Atom feeds that news sites and public
bodies publish for exactly this purpose.

    python scrape_news.py            print what it finds
    (build_site.py calls collect() and lists the results on news.html)

Like scrape_events.py it is polite: it uses the same fetcher, which checks robots.txt, names the bot and waits
between requests to a site. Only each story's headline, date, source, link and, where the feed offers one, the
address of its picture are kept; the story itself stays on the publisher's site (copyright), and the picture is
shown from the publisher's site, never copied.

To add a source, add a line to FEEDS: (name shown on the site, feed URL, region tag).
"""
import datetime as dt
import email.utils
import html
import re
import sys
import xml.etree.ElementTree as ET

from news_places import locate
from scrape_events import get

DAYS = 60                # keep stories from the last two months
PER_SOURCE = 12          # at most this many stories from any one source
ATOM = "{http://www.w3.org/2005/Atom}"

# UK public bodies, through GOV.UK's news feed (news and press releases only, no guidance pages)
GOVUK_ORGS = ["uk-atomic-energy-authority", "nuclear-decommissioning-authority", "sellafield-ltd",
              "great-british-energy-nuclear", "national-nuclear-laboratory", "office-for-nuclear-regulation",
              "nuclear-waste-services"]
GOVUK = ("https://www.gov.uk/search/news-and-communications.atom?"
         + "&".join(f"organisations[]={o}" for o in GOVUK_ORGS))

# (source name, feed, region). GOV.UK items are credited to the body that published them.
FEEDS = [
    ("GOV.UK", GOVUK, "uk"),
    ("Nuclear Industry Association", "https://www.niauk.org/feed/", "uk"),
    ("World Nuclear News", "https://www.world-nuclear-news.org/rss", "world"),
    ("NucNet", "https://www.nucnet.org/feed.rss", "world"),
    ("IAEA", "https://www.iaea.org/feeds/topnews", "world"),
    ("American Nuclear Society", "https://www.ans.org/news/feed/", "world"),
]

# Topics, found from words in the headline (a story can have several)
TOPICS = [
    ("fusion", "Fusion", r"fusion|tokamak|stellarator|\biter\b|\bstep\b|plasma|jet\b|culham|tritium"),
    ("waste", "Decommissioning and waste", r"decommission|waste|sellafield|dounreay|disposal|geological|legacy|clean-?up|\bgdf\b"),
    ("new-build", "New reactors and SMRs", r"\bsmrs?\b|small modular|new (nuclear )?reactors?|reactors? (restart|startup)|new build|sizewell|hinkley|wylfa|construction|first concrete|microreactor|\bamrs?\b"),
    ("skills", "Skills and careers", r"skill|graduate|apprentic|training|recruit|talent|student|career|workforce|academy|universit|phd|\bjobs\b"),
    ("medicine", "Medicine and isotopes", r"isotope|medical|medicine|cancer|radiotherap|radiopharm|\bmo-?99\b|diagnos"),
    ("policy", "Policy and regulation", r"policy|regulat|licen[cs]|government|minister|strategy|bill\b|funding|budget|\bonr\b|safety case"),
]
_TOPIC_RE = [(k, re.compile(p, re.I)) for k, _, p in TOPICS]

# GOV.UK's news feed doesn't say which body published a story, so credit it from the words in it (else "GOV.UK")
GOVUK_CREDIT = [("Sellafield Ltd", r"sellafield"), ("UKAEA", r"\bukaea\b|atomic energy authority|culham|fusion"),
                ("Nuclear Waste Services", r"nuclear waste services|\bnws\b|geological disposal"),
                ("GBE-N", r"great british energy|\bgbe-?n\b|\bsmr\b"), ("ONR", r"\bonr\b|office for nuclear regulation"),
                ("NNL", r"national nuclear laboratory|\bnnl\b"), ("NDA", r"\bnda\b|decommissioning authority|dounreay|magnox")]


def _date(s: str) -> dt.date | None:
    s = (s or "").strip()
    if not s:
        return None
    try:
        return dt.date.fromisoformat(s[:10])                  # Atom: 2026-12-31T10:00:00Z
    except ValueError:
        pass
    try:
        return email.utils.parsedate_to_datetime(s).date()    # RSS: Mon, 21 Dec 2026 11:57:16 GMT
    except (TypeError, ValueError):
        return None


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")


def _image(node) -> str:
    """The picture a feed gives for a story: an enclosure or media tag, else the first <img> in its HTML."""
    for c in node.iter():
        tag = c.tag.split("}")[-1]
        url = c.get("url") or c.get("href") or ""
        if tag in ("enclosure", "content", "thumbnail", "link") and (
                (c.get("type") or "").startswith("image/") or url.lower().split("?")[0].endswith(IMG_EXT)):
            return url
    for c in node.iter():
        if c.text and "<img" in c.text:
            m = re.search(r'<img[^>]+src="([^"]+)"', c.text)
            if m and m.group(1).lower().split("?")[0].endswith(IMG_EXT):
                return html.unescape(m.group(1))
    return ""


def read_feed(name: str, url: str, region: str) -> list[dict]:
    root = ET.fromstring(get(url).content)
    out = []
    for it in root.iter("item"):                                          # RSS
        if any((c.text or "").strip().lower() == "events" for c in it.findall("category")):
            continue                                                      # event pages, not news (NIA)
        out.append({"title": _clean(it.findtext("title")), "url": (it.findtext("link") or "").strip(),
                    "date": _date(it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date")),
                    "source": name, "image": _image(it), "_summary": _clean(it.findtext("description"))[:600]})
    for en in root.iter(ATOM + "entry"):                                  # Atom
        link = en.find(ATOM + "link")
        src = name
        if name == "GOV.UK":                                              # credit the body, not GOV.UK
            words = _clean(en.findtext(ATOM + "title")) + " " + _clean(en.findtext(ATOM + "summary"))
            src = next((who for who, rx in GOVUK_CREDIT if re.search(rx, words, re.I)), "GOV.UK")
        out.append({"title": _clean(en.findtext(ATOM + "title")), "url": link.get("href", "") if link is not None else "",
                    "date": _date(en.findtext(ATOM + "updated") or en.findtext(ATOM + "published")), "source": src,
                    "image": _image(en), "_summary": _clean(en.findtext(ATOM + "summary"))[:600]})
    for s in out:                                                         # some feeds still give http:// links
        for k in ("url", "image"):
            if s[k].startswith("http://"):
                s[k] = "https://" + s[k][7:]
        if not s["image"].startswith("https://"):
            s["image"] = ""
    since = dt.date.today() - dt.timedelta(days=DAYS)
    out = [s for s in out if s["title"] and s["url"].startswith("https://") and s["date"] and since <= s["date"] <= dt.date.today()]
    out.sort(key=lambda s: s["date"], reverse=True)
    for s in out:
        s["region"] = region
        s["topics"] = [k for k, rx in _TOPIC_RE if rx.search(s["title"])]
        where = locate(s["title"], s.pop("_summary", ""), region)   # the summary is used for this only, never kept
        if where:
            s["place"], s["lat"], s["lon"] = where
        s["date"] = s["date"].isoformat()
    return out[:PER_SOURCE]


def _key(title: str) -> str:
    """For spotting repeats: the same story on two sites, or a numbered series (IAEA's "Update 381", "Update 382")."""
    return re.sub(r"[^a-z]", "", title.lower())[:60]


def collect() -> tuple[list[dict], dict]:
    """Every feed, newest first, repeats removed. Returns (stories, errors by source)."""
    stories, errors, seen = [], {}, set()
    for name, url, region in FEEDS:
        try:
            got = read_feed(name, url, region)
            print(f"news  {name[:28]:28} {len(got):3} stories")
            stories += got
        except Exception as exc:                  # one broken feed shouldn't stop the rest
            errors[name] = f"{type(exc).__name__}: {exc}"
            print(f"news  {name[:28]:28} ERROR {errors[name]}")
    stories.sort(key=lambda s: s["date"], reverse=True)
    kept = []
    for s in stories:
        k = _key(s["title"])
        if k not in seen:
            seen.add(k)
            kept.append(s)
    return kept, errors


if __name__ == "__main__":
    found, errs = collect()
    for s in found:
        print(f'{s["date"]}  {s["source"][:22]:22}  {",".join(s["topics"]) or "-":22}  {s["title"][:80]}')
    print(f"{len(found)} stories, errors: {errs or 'none'}")
    sys.exit(0)
