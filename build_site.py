"""
Build the Chadwick Institute Young Nuclear Network website into site/.

    python build_site.py              scrape the event and conference sources, then build every page
    python build_site.py --offline    build from the last scrape (site/events.json), without going online

What goes where
    site.json                   names, the network's email (where the forms' emails go), Linktree, web address
    content/events/*.md         our own events
    content/news/*.md           news posts
    content/articles/*.md       articles by members
    content/opportunities/*.md  PhDs, jobs and placements (each drops off the site after its closing date)
    content/conferences.csv     conferences the committee adds by hand (dated)
    content/conference_series.csv   the directory of major conference series, by field
    content/images/             pictures used in posts and articles
    assets/                     style.css, site.js
Files whose names start with _ are skipped. See README.md for the header each kind of file needs.

The site is static: no database, no cookies, no analytics, no scripts from other sites. Sign-ups go to
an email the visitor sends from their own email app to the network's mailbox, so no personal data is handled by
the website, GitHub or any form service.
"""
import csv
import datetime as dt
import html
import hashlib
import json
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "site"
CONTENT = HERE / "content"
TODAY = dt.date.today()
CFG = json.loads((HERE / "site.json").read_text(encoding="utf-8"))
esc = html.escape


# --------------------------------------------------------------------------- content files
def read_md(path: Path) -> dict:
    """A content file: a '---' header of 'key: value' lines, then Markdown."""
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    meta, body = {}, text
    if text.startswith("---\n"):
        head, _, body = text[4:].partition("\n---\n")
        for line in head.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    meta["body"] = body.strip()
    meta["slug"] = path.stem
    return meta


def load(kind: str) -> list[dict]:
    folder = CONTENT / kind
    return [read_md(p) for p in sorted(folder.glob("*.md")) if not p.name.startswith("_")] if folder.exists() else []


def date_of(s: str):
    try:
        return dt.date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- a small, safe Markdown
SAFE_URL = re.compile(r"^(https?://|mailto:|#|\.{0,2}/|[\w.-]+(/|\.html|\.jpe?g|\.png|\.webp|\.svg|#|$))", re.I)


def inline(s: str) -> str:
    """Escape everything first, then turn back on only links, images, bold and italic."""
    s = esc(s, quote=True)

    def link(m, image=False):
        label, url = m.group(1), html.unescape(m.group(2)).strip()
        if not SAFE_URL.match(url):
            return label
        u = esc(url, quote=True)
        if image:
            return f'<img src="{u}" alt="{label}" loading="lazy">'
        ext = ' target="_blank" rel="noopener noreferrer"' if url.startswith("http") else ""
        return f'<a href="{u}"{ext}>{label}</a>'
    s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", lambda m: link(m, True), s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    return s


def markdown(text: str) -> str:
    """Paragraphs, ## and ### headings, - and 1. lists, > quotes. Raw HTML is shown as text, never run."""
    out, para, items, kind = [], [], [], None

    def flush():
        nonlocal para, items, kind
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
        if items:
            out.append(f"<{kind}>" + "".join(f"<li>{inline(i)}</li>" for i in items) + f"</{kind}>")
        para, items, kind = [], [], None

    for line in text.splitlines():
        s = line.strip()
        if not s:
            flush()
        elif m := re.match(r"(#{2,3})\s+(.*)", s):
            flush()
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
        elif m := re.match(r"[-*]\s+(.*)", s):
            if kind != "ul":
                flush()
                kind = "ul"
            items.append(m.group(1))
        elif m := re.match(r"\d+[.)]\s+(.*)", s):
            if kind != "ol":
                flush()
                kind = "ol"
            items.append(m.group(1))
        elif s.startswith(">"):
            flush()
            out.append(f"<blockquote><p>{inline(s.lstrip('> '))}</p></blockquote>")
        elif items:
            items[-1] += " " + s
        else:
            para.append(s)
    flush()
    return "\n".join(out)


# --------------------------------------------------------------------------- dates
def fmt(d: dt.date, weekday=True) -> str:
    return d.strftime("%a %d %b %Y" if weekday else "%d %B %Y").replace(" 0", " ").lstrip("0")


def span(s: dt.date, f: dt.date) -> str:
    return fmt(s) if s == f else f"{fmt(s)} to {fmt(f)}"


def date_box(s: dt.date | None, f: dt.date | None = None, tbc=False) -> str:
    if tbc or not s:
        return '<div class="date tbc" aria-hidden="true"><b>TBC</b><span>date</span></div>'
    f = f or s
    if s == f:
        top, bottom = f"{s.day}", s.strftime("%b")
    elif (s.year, s.month) == (f.year, f.month):
        top, bottom = f"{s.day}–{f.day}", s.strftime("%b")
    else:
        top, bottom = f"{s.day}", f"{s.strftime('%b')}–{f.strftime('%b')}"
    return f'<div class="date" aria-hidden="true"><b>{top}</b><span>{bottom}</span></div>'


# --------------------------------------------------------------------------- shared pieces
LOGO = ('<svg viewBox="-1.3 -1.1 2.9 2.2" aria-hidden="true" focusable="false">'
        '<path fill="currentColor" d="M0.568 -0.616 A1 1 0 1 0 0.568 0.616 L0.332 0.431 A0.7 0.7 0 1 1 0.332 -0.431 Z"/>'
        '<circle cx="-0.22" cy="0" r="0.3" fill="#E0B64A"/><circle cx="0.42" cy="0" r="0.085" fill="#E0B64A"/>'
        '<circle cx="0.70" cy="0" r="0.07" fill="#E0B64A"/><circle cx="0.96" cy="0" r="0.055" fill="#E0B64A"/>'
        '<circle cx="1.20" cy="0" r="0.04" fill="#E0B64A"/></svg>')

MARK = ('<svg class="mark" viewBox="-1.24 -1.02 2.69 2.04" aria-hidden="true" focusable="false">'
        '<path class="ring" d="M0.568 -0.616 A1 1 0 1 0 0.568 0.616 L0.332 0.431 A0.7 0.7 0 1 1 0.332 -0.431 Z"/>'
        '<circle class="dot" cx="-0.22" cy="0" r="0.3"/>'
        '<circle class="dot trail" cx="0.42" cy="0" r="0.085"/><circle class="dot trail" cx="0.70" cy="0" r="0.07"/>'
        '<circle class="dot trail" cx="0.96" cy="0" r="0.055"/><circle class="dot trail" cx="1.20" cy="0" r="0.04"/>'
        '<circle class="dot trail" cx="1.40" cy="0" r="0.028"/></svg>')

TRAIL = '<span class="trail" aria-hidden="true"><i></i><i></i><i></i><i></i></span>'

NAV = [("index.html", "Home"), ("events.html", "What's on"), ("opportunities.html", "Opportunities"),
       ("news.html", "News"), ("resources.html", "Resources"), ("research.html", "Research"), ("play.html", "Play"), ("about.html", "About"),
       ("members.html", "Members")]
# pages that sit under a menu item (they light it up, and show a small tab bar between them)
NAV_PARENT = {"conferences.html": "events.html", "calendar.html": "events.html", "articles.html": "news.html", "partners.html": "about.html",
              "chadwick.html": "about.html"}
SUBNAV = {"events.html": [("events.html", "Events"), ("conferences.html", "Conferences"), ("calendar.html", "Calendar")],
          "news.html": [("news.html", "News"), ("articles.html", "Articles by members")],
          "about.html": [("about.html", "About us"), ("chadwick.html", "Chadwick in Liverpool"), ("partners.html", "Work with us")]}


def subnav(current: str) -> str:
    """Tabs between the pages under one menu item (Events | Conferences and so on)."""
    group = SUBNAV.get(NAV_PARENT.get(current, current))
    if not group:
        return ""
    tabs = "".join(f'<a href="{h}"{" aria-current=\"page\"" if h == current else ""}>{esc(l)}</a>' for h, l in group)
    return f'<nav class="subnav" aria-label="In this section">{tabs}</nav>'

sys.path.insert(0, str(HERE))
import geomap  # noqa: E402  (the conference map)

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; "
       "font-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; "
       "base-uri 'self'; form-action 'none'")



def ext(url: str) -> str:
    """Attributes for a link that leaves the site."""
    return ' target="_blank" rel="noopener noreferrer"' if url.startswith("http") else ""


MAIL_ICON = ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M3 6h18v12H3z" fill="none" stroke="currentColor" '
             'stroke-width="1.8" stroke-linejoin="round"/><path d="m3.5 6.5 8.5 7 8.5-7" fill="none" stroke="currentColor" stroke-width="1.8" '
             'stroke-linejoin="round"/></svg>')


def email_block(label="Email us") -> str:
    """Our address as a mail link, with a button that copies it (mail links don't open everywhere)."""
    e = esc(CFG["email"])
    return (f'<p class="copy"><a class="mail" href="mailto:{e}">{MAIL_ICON}<span class="mail-addr">{e}</span></a>'
            f'<button type="button" class="copy-btn" data-copy="{e}" aria-label="Copy the address {e}"><span>Copy</span></button></p>')


# brand marks (Simple Icons, CC0), shown in each brand's own colour
LINKEDIN_SVG = ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="#0A66C2" d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"/></svg>')
WHATSAPP_SVG = ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="#25D366" d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z"/></svg>')


def social_links(cls: str = "social") -> str:
    """LinkedIn and WhatsApp buttons with their logos."""
    out = []
    if CFG.get("linkedin"):
        out.append(f'<a href="{esc(CFG["linkedin"])}"{ext(CFG["linkedin"])}>{LINKEDIN_SVG}<span>Follow us on LinkedIn</span></a>')
    if CFG.get("whatsapp"):
        out.append(f'<a href="{esc(CFG["whatsapp"])}"{ext(CFG["whatsapp"])}>{WHATSAPP_SVG}<span>Join our WhatsApp group</span></a>')
    return f'<p class="{cls}">{"".join(out)}</p>' if out else ""


# ---------------------------------------------------------------------------- talk recordings (content/videos/)
VIDEOS = CONTENT / "videos"
SUB_LANGS = [("en", "English"), ("zh", "中文 (简体)"), ("es", "Español"), ("fr", "Français"), ("de", "Deutsch"),
             ("ar", "العربية"), ("hi", "हिन्दी")]


def talks() -> list[dict]:
    """The recorded talks (content/videos/videos.json), each with its video, poster and subtitle files."""
    f = VIDEOS / "videos.json"
    out = []
    for v in (json.loads(f.read_text(encoding="utf-8")) if f.exists() else []):
        if (VIDEOS / f"{v['id']}.mp4").exists():
            v["subs"] = [(c, n) for c, n in SUB_LANGS if (VIDEOS / f"{v['id']}.{c}.vtt").exists()]
            v["mb"] = round((VIDEOS / f"{v['id']}.mp4").stat().st_size / 1e6)
            out.append(v)
    return out


def video_minutes(v: dict) -> int:
    """The talk's length, from the end of its last English subtitle (no video library needed)."""
    f = VIDEOS / f"{v['id']}.en.vtt"
    ends = re.findall(r"--> (\d+):(\d+):(\d+)", f.read_text(encoding="utf-8")) if f.exists() else []
    return round((int(ends[-1][0]) * 3600 + int(ends[-1][1]) * 60 + int(ends[-1][2])) / 60) if ends else 0


def talk_card(v: dict) -> str:
    d = date_of(v["date"])
    return (f'<article class="talk-card"><a href="talks/{esc(v["id"])}.html">'
            f'<span class="talk-thumb"><img src="videos/{esc(v["id"])}.jpg" alt="" loading="lazy" decoding="async">'
            f'<span class="play" aria-hidden="true"></span><span class="len">{video_minutes(v)} min</span></span>'
            f'<span class="talk-txt"><strong>{esc(v["title"][:1].upper() + v["title"][1:])}</strong>'
            f'<span class="muted small">{esc(v["speaker"])} · {fmt(d, False) if d else ""} · subtitles in {len(v["subs"])} languages</span></span></a></article>')


def talk_page(v: dict):
    vid = esc(v["id"])
    tracks = "".join(f'<track kind="subtitles" src="../videos/{vid}.{c}.vtt" srclang="{c}" label="{esc(n)}"{" default" if c == "en" else ""}>'
                     for c, n in v["subs"])
    sub_opts = '<option value="">Off</option>' + "".join(
        f'<option value="{c}">{esc(n)}{"" if c == "en" else " (machine translated)"}</option>' for c, n in v["subs"])
    speeds = "".join(f'<option value="{x}">{x}×</option>' for x in ("0.5", "0.75", "1", "1.25", "1.5", "1.75", "2"))
    title = v["title"][:1].upper() + v["title"][1:]
    d = date_of(v["date"])
    body = page_head(esc(title), f'{esc(v["speaker"])}: {esc(v["role"])}. {esc(v["event"])}.',
                     crumb='<a class="crumb" href="../resources.html#talks">Talk recordings</a>')
    body += f"""<section class="section"><div class="wrap player" data-player="{vid}" data-title="{esc(title)}" data-speaker="{esc(v['speaker'])}">
  <div class="player-main">
    <video controls preload="metadata" playsinline poster="../videos/{vid}.jpg" crossorigin="anonymous">
      <source src="../videos/{vid}.mp4" type="video/mp4">{tracks}
      <p>Your browser can't play this video. <a href="../videos/{vid}.mp4">Download it</a> instead.</p>
    </video>
    <div class="player-bar">
      <button type="button" class="btn btn-line" data-back aria-label="Back 10 seconds">↺ 10s</button>
      <button type="button" class="btn btn-line" data-fwd aria-label="Forward 10 seconds">10s ↻</button>
      <label>Subtitles <select data-subs>{sub_opts}</select></label>
      <label>Size <select data-capsize><option value="s">Small</option><option value="m">Medium</option><option value="l">Large</option><option value="xl">Extra large</option></select></label>
      <label>Speed <select data-speed>{speeds}</select></label>
      <button type="button" class="btn btn-gold hidden" data-resume>Resume at <span></span></button>
    </div>
    <p class="small muted">{esc(v["summary"])}</p>
    <p class="small muted">Subtitles other than English are machine translated, so expect some mistakes. Shortcuts: space to play or pause,
      J and L to skip 10 seconds, &lt; and &gt; to change speed, C for subtitles, F for full screen, M to mute.
      <a href="../videos/{vid}.mp4" download>Download the video</a> ({v["mb"]} MB).</p>
  </div>
  <aside class="transcript">
    <div class="t-head"><h2>Transcript</h2>
      <label class="follow"><input type="checkbox" data-follow checked> Follow the talk</label></div>
    <label class="search"><span class="visually-hidden">Search the transcript</span><input type="search" data-tsearch placeholder="Search the transcript"></label>
    <span class="small muted" data-tcount></span>
    <ol data-transcript><li class="muted">Loading the transcript.</li></ol>
    <button type="button" class="link-btn" data-tdownload>Download the transcript</button>
  </aside>
</div></section>
<script src="../assets/player.js?v={asset_v('player.js')}" defer></script>"""
    write(f"talks/{v['id']}.html", layout(f"talks/{v['id']}.html", title, body,
                                          f"Watch {title} by {v['speaker']}, with subtitles in {len(v['subs'])} languages.", "resources.html"))


def nav_social() -> str:
    """LinkedIn and WhatsApp in the header: logos only on wide screens, logo and name in the phone menu."""
    out = ""
    for key, svg, name in (("linkedin", LINKEDIN_SVG, "LinkedIn"), ("whatsapp", WHATSAPP_SVG, "WhatsApp group")):
        if CFG.get(key):
            out += (f'<a class="nav-social" href="{esc(CFG[key])}"{ext(CFG[key])} aria-label="{name}" title="{name}">'
                    f'{svg}<span>{name}</span></a>')
    return out


def accounts_on() -> bool:
    """Member accounts run on the p520 form server (forms_server/members.py), so they're on whenever it is."""
    return bool(forms_api())


def members_api() -> str:
    return forms_api().rsplit("/", 1)[0] + "/members/" if forms_api() else ""


def forms_api() -> str:
    """The p520 form server's address (site.json forms_api); empty means the forms fall back to email."""
    return CFG.get("forms_api", "") if CFG.get("forms_api", "").startswith("https://") else ""


def mail_form(fid: str, subject: str, subject_field: str, fields: list, send: str, note: str = "",
              api_send: str = "Send", api_note: str = "", thanks: str = "", sections: dict | None = None) -> str:
    """An on-page form. With forms_api set in site.json, Send posts the answers to the network's form server
    (on the p520); if that can't be reached, it falls back to opening the visitor's email app with everything
    filled in. Without forms_api, only the email route is used. fields: (name, label, kind, required, options[, hint])
    with kind text | email | url | tel | select | checks | area | agree. A select with up to four short options is shown
    as buttons. sections: {field name: heading shown before it}."""
    api = forms_api()
    rows = []
    for name, label, kind, req, opts, *more in fields:
        if sections and name in sections:
            rows.append(f'<h3 class="form-sec">{esc(sections[name])}</h3>')
        hint = f'<small class="hint">{esc(more[0])}</small>' if more and more[0] else ""
        r = " required" if req else ""
        star = "" if req or kind == "agree" else ' <span class="opt">(optional)</span>'
        fid_n = f"{fid}-{name}"
        if kind == "select" and len(opts) <= 4 and all(len(x) <= 30 for x in opts):      # a few short choices: buttons
            o = "".join(f'<label><input type="radio" name="{esc(label)}" value="{esc(x)}"{r}><span>{esc(x)}</span></label>' for x in opts)
            rows.append(f'<fieldset class="field"><legend>{esc(label)}{star}</legend>{hint}<div class="pills">{o}</div></fieldset>')
        elif kind == "select":
            o = "".join(f"<option>{esc(x)}</option>" for x in opts)
            rows.append(f'<label class="field" for="{fid_n}"><span>{esc(label)}{star}</span>{hint}'
                        f'<select id="{fid_n}" name="{esc(label)}"{r}><option value="">Choose one</option>{o}</select></label>')
        elif kind == "checks":
            o = "".join(f'<label><input type="checkbox" name="{esc(label)}" value="{esc(x)}"> {esc(x)}</label>' for x in opts)
            rows.append(f'<fieldset class="field"{" data-need-one" if req else ""}><legend>{esc(label)}{star}</legend>{hint}<div class="boxes">{o}</div></fieldset>')
        elif kind == "area":
            rows.append(f'<label class="field wide" for="{fid_n}"><span>{esc(label)}{star}</span>{hint}'
                        f'<textarea id="{fid_n}" name="{esc(label)}" rows="{6 if hint else 4}" maxlength="5000"{r}></textarea></label>')
        elif kind == "agree":
            rows.append(f'<label class="agree wide"><input type="checkbox" name="{esc(label)}" value="Yes"{r}> <span>{esc(label)}</span></label>')
        else:
            auto = {"email": "email", "tel": "tel", "url": "url"}.get(kind, "")
            ac = {"Full name": "name", "Your name": "name", "Contact name": "name", "Name": "name", "Email": "email",
                  "Email address": "email", "Phone": "tel", "Organisation": "organization", "Job title": "organization-title"}.get(label, "off")
            rows.append(f'<label class="field" for="{fid_n}"><span>{esc(label)}{star}</span>{hint}'
                        f'<input id="{fid_n}" name="{esc(label)}" type="{auto or "text"}" autocomplete="{ac}" maxlength="300"{r}></label>')
    e = esc(CFG["email"])
    note = api_note if api else note
    trap = ('<div class="hp" aria-hidden="true"><label>Leave this box empty <input type="text" name="website" tabindex="-1" '
            'autocomplete="off"></label></div>') if api else ""
    api_attr = f' data-api="{esc(api)}" data-form="{esc(fid)}"' if api else ""
    done = f"""
  <div class="sent hidden" role="status" tabindex="-1" data-sent-api>
    <p><strong>Thank you, that's reached us.</strong> {esc(thanks or "We'll reply by email, usually within a week.")}</p>
    <p class="small">Something wrong? Email us at <code>{e}</code>.</p>
  </div>""" if api else ""
    return f"""<form class="mailform" id="{fid}" data-mailform data-to="{e}" data-subject="{esc(subject)}" data-subject-field="{esc(subject_field)}"{api_attr} novalidate>
  <div class="grid">{''.join(rows)}</div>{trap}
  {f'<p class="small muted">{note}</p>' if note else ''}
  <div class="actions"><button class="btn btn-navy" type="submit">{esc(api_send if api else send)}</button></div>
  <p class="form-error hidden" role="alert" data-error>Please fill in the boxes marked in gold.</p>{done}
  <div class="sent hidden" role="status" data-sent>
    <p data-sent-fallback class="hidden"><strong>We couldn't reach our form server just now,</strong> so we've opened your email app instead.</p>
    <p><strong>Your email app should now be open with this message ready.</strong> Check it, then press send there.
      Nothing goes to us until you do.</p>
    <p class="small">No email app opened? Copy the message and send it to <code>{e}</code> yourself.</p>
    <div class="actions"><button class="btn btn-line" type="button" data-copy-form>Copy the message</button></div>
  </div>
  <noscript><p class="note">This form needs JavaScript. You can email us instead at {e}.</p></noscript>
</form>"""


JOIN_FIELDS = [
    ("name", "Full name", "text", True, None),
    ("email", "Email", "email", True, None),
    ("status", "I am", "select", True, ["An undergraduate", "An MSc student", "A PhD, MPhil or MRes student", "A postdoc",
                                         "University staff", "Working in industry", "Other"]),
    ("dept", "Department or organisation", "text", True, None),
    ("interests", "I'm interested in", "checks", False, ["Radiation detection", "Radiation protection", "Fusion",
        "Reactor physics", "Nuclear materials", "Decommissioning and waste", "Nuclear medicine",
        "Nuclear data and modelling", "Policy", "Careers and industry"]),
    ("more", "Anything else you'd like us to know", "area", False, None),
    ("consent", "I agree to the network keeping these details to send me news of its events and opportunities. "
                "I can unsubscribe at any time.", "agree", True, None),
]
PARTNER_FIELDS = [
    ("name", "Your name", "text", True, None),
    ("email", "Email", "email", True, None),
    ("org", "Organisation", "text", True, None),
    ("title", "Job title", "text", False, None),
    ("help", "I'd like to", "checks", False, ["Give a talk", "Run a workshop or careers session", "Host a visit",
        "Share an opportunity", "Mentor someone", "Support an event", "Help with the summer school", "Talk it through first"]),
    ("how", "In person or online", "select", False, ["In person", "Online", "Either"]),
    ("when", "Roughly when suits you", "text", False, None),
    ("details", "Anything else: a topic, an idea, a question", "area", False, None),
    ("thanks", "You may thank us by name on the website and LinkedIn.", "agree", False, None),
    ("consent", "You may contact me about this.", "agree", True, None),
]
PAPER_FIELDS = [
    ("name", "Your name", "text", True, None),
    ("email", "Email", "email", True, None),
    ("title", "Title", "text", True, None),
    ("authors", "Authors", "text", True, None),
    ("link", "Link (DOI, arXiv or journal page)", "url", False, None),
    ("kind", "What it is", "select", True, ["Journal paper", "Preprint", "Conference paper or poster", "Report", "Thesis or chapter", "Other"]),
    ("summary", "Abstract or a short summary", "area", True, None),
    ("rights", "I'm an author, and sharing it here is allowed (open access, a preprint, or the publisher permits it).", "agree", True, None),
    ("safe", "Nothing in it is confidential, commercially sensitive or export-controlled.", "agree", True, None),
]
ARTICLE_FIELDS = [
    ("name", "Name", "text", True, None),
    ("email", "Email", "email", True, None),
    ("role", "Role and department", "text", True, None),
    ("title", "Working title", "text", True, None),
    ("summary", "What it's about, in two or three sentences", "area", True, None),
    ("pics", "Any pictures are mine or used with permission.", "agree", True, None),
    ("safe", "Nothing in it is confidential, commercially sensitive or export-controlled.", "agree", True, None),
    ("publish", "I agree to it being published on this website with my name.", "agree", True, None),
]

# ---- forms for our own roles (Opportunities page) and for event sign-ups. The role questions match
# marketing/forms/opportunities/make_forms.py (the Microsoft Forms versions); change both together.
STATUS_CHOICES = ["Undergraduate student", "Master's student", "PhD researcher", "Postdoc or early-career staff", "Other"]
TIME_CHOICES = ["About an hour a month", "A few hours a month", "More around events", "Not sure yet"]
ROLE_CONSENT = ("I agree to the network keeping these details to organise this, seen only by the committee. "
                "I can ask for them to be deleted at any time.")


def _who(status=True):
    f = [("name", "Full name", "text", True, None), ("email", "Email address", "email", True, None, "We'll reply here."),
         ("dept", "Department or organisation", "text", True, None)]
    return f + ([("status", "Which best describes you?", "select", True, STATUS_CHOICES)] if status else [])


_END = [("more", "Anything else?", "area", False, None), ("consent", ROLE_CONSENT, "agree", True, None)]
# key: (page title, subject, intro, fields)
ROLE_FORMS = {
    "year_rep": ("Become a year rep", "Year rep",
        "Year reps are the network's voice for their year of study: they pass on news, tell us what people want, and help at "
        "events. It's a small commitment that fits around your studies.",
        _who() + [("year", "Which year are you in?", "select", True, ["1st year", "2nd year", "3rd year", "4th year or later", "Other"], "Of your degree or PhD."),
                  ("course", "Your course or programme", "text", True, None, "For example MPhys Physics, or PhD in Engineering."),
                  ("why", "Why would you like to be a rep, and what would you like the network to do for your year?", "area", True, None),
                  ("time", "How much time could you give?", "select", True, TIME_CHOICES)] + _END),
    "cohort_rep": ("Become a cohort rep", "Cohort rep",
        "Cohort reps link a doctoral cohort, such as RAPTOR or SATURN-2, with the network: they bring the cohort's ideas to the "
        "committee and help share events and opportunities.",
        _who(False) + [("cohort", "Which cohort are you in?", "select", True, ["RAPTOR", "SATURN-2", "Other"]),
                       ("year", "Which year of your PhD are you in?", "select", True, ["1st year", "2nd year", "3rd year", "4th year or later"]),
                       ("why", "What would you like the network to do for your cohort?", "area", True, None),
                       ("time", "How much time could you give?", "select", True, TIME_CHOICES)] + _END),
    "company_ambassador": ("Become a company ambassador", "Company ambassador",
        "Company ambassadors are our link with an employer: someone on a placement or internship, on an industry-funded PhD, "
        "or working there. They help us set up talks, visits and careers sessions.",
        _who() + [("company", "Which company or organisation?", "text", True, None),
                  ("link", "How are you connected to it?", "select", True, ["On a placement or internship",
                      "My PhD is funded or co-supervised by them", "I work there", "Other"]),
                  ("help", "How could you help?", "checks", True, ["Suggest or arrange a speaker", "Help arrange a site visit",
                      "Help run a careers session", "Share opportunities with the network", "Something else"], "Tick as many as you like."),
                  ("ok", "Would your company be happy for you to do this?", "select", True, ["Yes", "I need to check", "Not sure"])] + _END),
    "mentor": ("Find me a mentor", "Find me a mentor",
        "We'll match you with someone a few steps ahead of you, in academia or industry, for occasional career conversations. "
        "Tell us a little about yourself and what you'd like help with.",
        _who() + [("area", "Your research area or interests", "text", True, None),
                  ("help", "What would you like help with?", "checks", True, ["Careers after a PhD", "Getting into industry",
                      "An academic career", "Fellowships and funding", "Chartership and professional bodies",
                      "Balancing work and life", "Something else"], "Tick as many as you like."),
                  ("from", "Would you prefer a mentor from", "select", True, ["Academia", "Industry", "Either"]),
                  ("meet", "How would you like to meet?", "select", True, ["In person", "Online", "Either"]),
                  ("often", "How often?", "select", True, ["Once a term", "About once a month", "Whatever suits us both"]),
                  ("more", "Anything else we should know to find a good match?", "area", False, None),
                  ("consent", ROLE_CONSENT, "agree", True, None)]),
}


def role_page_name(key: str) -> str:
    return key.replace("_", "-") + ".html"


def form_page(path: str, title: str, intro: str, crumb_href: str, crumb_text: str, form_html: str, current: str, desc: str):
    crumb = f'<a class="crumb" href="{crumb_href}">{esc(crumb_text)}</a>'
    body = (f'{page_head(esc(title), intro, crumb)}<section class="form-band form-page"><div class="wrap">{form_html}'
            f'<p class="small muted">See our <a href="privacy.html">privacy notice</a> for how we look after your answers.</p>'
            f'</div></section>')
    write(path, layout(path, title, body, desc, current))


def event_form_page(e: dict):
    """A sign-up or entry form for one of our events (front matter: signup: form, optional form_ask, form_hint)."""
    fields = [("name", "Full name", "text", True, None), ("email", "Email", "email", True, None),
              ("study", "Course or job, and department", "text", True, None)]
    if e.get("form_ask"):
        fields.append(("answer", e["form_ask"], "area", True, None, e.get("form_hint", "")))
    if str(e.get("form_needs", "yes")).lower() != "no":
        fields.append(("needs", "Access or dietary needs", "area", False, None, "Only if it helps us plan. We'll delete this after the event."))
    fields += [("consent", "I agree to the network keeping these details to organise this event, seen only by the committee. "
                           "They're deleted after the event.", "agree", True, None)]
    key = e.get("id") or e["slug"]
    label = e.get("signup_label") or "Sign up"
    html_form = mail_form(f"event-{key}", e["title"], "Full name", fields, "Write the email", api_send=label,
                          thanks="We'll be in touch by email.",
                          sections={"name": "About you", "answer": "Your entry" if "enter" in label.lower() else "About the visit"}
                          if e.get("form_ask") else None)
    deadline = date_of(e.get("deadline"))
    intro = f"{esc(label)} here." + (f" {'Entries close' if 'enter' in label.lower() else 'Closes'} {fmt(deadline)}." if deadline else "")
    form_page(f"signup-{key}.html", e["title"], intro, f"events.html#{key}", "Back to the event", html_form, "events.html",
              f"{label}: {e['title']}")


def layout(path: str, title: str, body: str, description: str, current: str = "", head_extra="", csp: str = "", image=None) -> str:
    csp = csp or CSP
    if forms_api():                                      # let the forms post to the form server
        u = urllib.parse.urlsplit(forms_api())
        csp = csp.replace("connect-src 'self'", f"connect-src 'self' {u.scheme}://{u.netloc}", 1)
    depth = path.count("/")
    root = "../" * depth
    lit = NAV_PARENT.get(current, current)
    links = "".join(
        f'<a href="{root}{href}"{" aria-current=\"page\"" if href == lit else ""}>{label}</a>'
        for href, label in NAV[1:]
        if not (href == "research.html" and not CFG.get("research_open"))          # hidden while locked
        and not (href == "members.html" and accounts_on()))                        # then it's the gold button
    join_href, join_label = "join.html", "Join / Sign in"
    # Signed-in members see their profile here instead, linking to members.html (site.js reads the saved session
    # token; no network call). Signing in is offered on the join page.
    auth_attr = ""
    if accounts_on():
        auth_attr = f' data-auth="ciynn-session" data-label="{esc(join_label)}" data-href="{root}{join_href}"'
    full_title = f"{title} | {CFG['name']}" if title != CFG["name"] else title
    canonical = CFG["base_url"] + ("" if path == "index.html" else short(path))
    og_image = ""
    if image:                                            # (file in assets/, width, height, alt): the link preview picture
        f, w, h, alt = image
        og_image = (f'\n<meta property="og:image" content="{esc(CFG["base_url"] + "assets/" + f)}?v={asset_v(f)}">'
                    f'\n<meta property="og:image:width" content="{w}">\n<meta property="og:image:height" content="{h}">'
                    f'\n<meta property="og:image:alt" content="{esc(alt)}">\n<meta name="twitter:card" content="summary_large_image">')
    return f"""<!DOCTYPE html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{esc(canonical)}">{og_image}
<meta name="theme-color" content="#121A4A">
<link rel="icon" href="{root}assets/favicon.svg?v={asset_v('favicon.svg')}" type="image/svg+xml">
<link rel="stylesheet" href="{root}assets/fonts.css?v={asset_v('fonts.css')}">
<link rel="stylesheet" href="{root}assets/style.css?v={asset_v('style.css')}">
<link rel="alternate" type="application/rss+xml" title="News" href="{root}feed.xml">
{head_extra}</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site-head">
  <div class="wrap">
    <a class="lockup" href="{root}index.html" aria-label="{esc(CFG['name'])}: home">{LOGO}<div><b>CHADWICK</b><span>YOUNG NUCLEAR NETWORK</span></div></a>
    <button class="menu-btn" type="button" aria-expanded="false" aria-controls="nav">Menu</button>
    <nav class="nav" id="nav" aria-label="Main">{links}{nav_social()}<a class="join" href="{root}{join_href}"{' aria-current="page"' if current == join_href else ""}{auth_attr}>{join_label}</a></nav>
  </div>
</header>
<main id="main">
{body}
</main>
<footer class="site-foot">
  <div class="wrap">
    <div><b>{esc(CFG['name'])}</b>
      <p>A student-led network for nuclear researchers at Liverpool, hosted by the {esc(CFG['host'])}.</p></div>
    <div><b>Get involved</b><ul>
      <li><a href="{root}join.html">Join the network</a></li><li><a href="{root}partners.html">Work with us</a></li>
      <li><a href="{root}articles.html#write">Write for us</a></li><li><a class="foot-social" href="{CFG['linkedin']}"{ext(CFG['linkedin'])}>{LINKEDIN_SVG}LinkedIn</a></li>
      <li><a class="foot-social" href="{CFG['whatsapp']}"{ext(CFG['whatsapp'])}>{WHATSAPP_SVG}WhatsApp group</a></li>
      <li><a href="{CFG['linktree']}"{ext(CFG['linktree'])}>Linktree</a></li></ul></div>
    <div><b>Contact</b><ul>
      <li><a href="mailto:{esc(CFG['email'])}">{esc(CFG['email'])}</a></li>
      <li><a href="{root}privacy.html">Privacy</a></li><li><a href="{root}accessibility.html">Accessibility and credits</a></li>
      <li><a href="{root}feed.xml">News feed (RSS)</a></li></ul></div>
    <p class="legal">Listings from other organisations belong to them: check the organiser's page before booking.
      Updated {fmt(TODAY, False)}.</p>
  </div>
</footer>
<script src="{root}assets/site.js?v={asset_v('site.js')}" defer></script>
</body>
</html>
"""


def page_head(title: str, intro: str = "", crumb: str = "", tabs_for: str = "") -> str:
    return (f'<section class="page-head"><div class="wrap">{subnav(tabs_for) if tabs_for else ""}{crumb}<h1>{title}</h1>'
            f'{f"<p>{intro}</p>" if intro else ""}</div></section>')


def asset_v(name: str) -> str:
    """A short fingerprint of an asset file: links carry ?v=<it>, so browsers fetch a changed file straight away
    instead of using a cached old copy (Cloudflare tells them to keep files for hours)."""
    return hashlib.sha256((HERE / "assets" / name).read_bytes()).hexdigest()[:10]


def short(url: str) -> str:
    """One of our page addresses without .html (GitHub Pages serves /news for news.html); index.html becomes its folder."""
    m = re.fullmatch(r"(.*?)(index)?\.html(#.*)?", url)
    if not m:
        return url
    path = m.group(1) or ("./" if m.group(2) else "")
    return path + (m.group(3) or "")


def short_links(html_text: str) -> str:
    """Drops .html from every link to our own pages (relative, or under base_url); other sites' links are left alone."""
    base = re.escape(CFG["base_url"])
    return re.sub(r'((?:href|data-href|content)=")((?:' + base + r')?(?![a-z]+:|//)[^"#?\s]*?\.html(?:#[^"]*)?)(?=")',
                  lambda m: m.group(1) + short(m.group(2)), html_text)


def write(path: str, html_text: str):
    target = OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(short_links(html_text), encoding="utf-8")


# --------------------------------------------------------------------------- conferences: what field?
FIELDS = [   # checked in this order; the first match wins
    ("Nuclear physics", r"nuclear (structure|physics|data|astro)|exotic|hadron|radioactive beam|nuclei|quark|neutrino"),
    ("Fusion and plasma", r"fusion|plasma|tokamak|stellarator"),
    ("Nuclear medicine and medical physics", r"medic|radiotherap|radiopharm|imaging|theranost|oncolog|clinical|patient|cancer|health|cardiol|ultrasound|optical radiation"),
    ("Radiation protection", r"radiation protection|radiolog|dosim|exposure|emergenc|radiation safety"),
    ("Detectors and instrumentation", r"detector|instrument|sensor|measurement|spectroscop|accelerator"),
    ("Nuclear energy and engineering", r"reactor|power|npp|plant|smr|energy|fuel|decommission|waste|engineering|safety|safeguard|security|transport|material"),
    ("Nuclear applications", r"hydrolog|isotope|agricultur|insect|food|water|environment|industr|tracer"),
]
FIELD_KEYS = {name: re.sub(r"[^a-z]", "", name.lower())[:12] for name, _ in FIELDS}
ORG_FIELD = {"IPEM": "Nuclear medicine and medical physics", "SRP": "Radiation protection"}
CONF_WORDS = re.compile(r"conference|congress|symposium|summer school|school on|workshop|annual meeting|forum", re.I)


CAREERS = re.compile(r"career|\bcv\b|skills|chartership|professional|mentor|network(ing)?\b|jobs?\b|phd|student|early.career|graduate|ygn|leadership", re.I)
EUROPE = set("""albania andorra austria belgium bosnia bulgaria croatia cyprus czech denmark estonia finland france germany greece
hungary iceland ireland italy latvia liechtenstein lithuania luxembourg malta moldova monaco montenegro netherlands norway
poland portugal romania serbia slovakia slovenia spain sweden switzerland ukraine""".split())
N_AMERICA = {"united states", "canada", "mexico"}


def interests_of(text: str, org: str = "") -> list[str]:
    keys = [FIELD_KEYS[name] for name, rx in FIELDS if re.search(rx, text, re.I)]
    if not keys and org.split(" / ")[0] in ORG_FIELD:
        keys = [FIELD_KEYS[ORG_FIELD[org.split(" / ")[0]]]]
    if CAREERS.search(text):
        keys.append("careers")
    return keys


def region_of(country: str, location: str = "") -> str:
    c = (country or "").lower()
    if re.search(r"online|virtual|webinar|teams|zoom", location or "", re.I):
        return "online"
    if c in ("united kingdom", "uk") or not c and not location:
        return "uk"
    if c.split()[0] in EUROPE if c else False:
        return "europe"
    if c in N_AMERICA:
        return "namerica"
    return "world" if c else "uk"


def field_of(title: str, org: str = "") -> str:
    for name, rx in FIELDS:
        if re.search(rx, title, re.I):
            return name
    return ORG_FIELD.get(org.split(" / ")[0], "Nuclear applications")


# --------------------------------------------------------------------------- pages
def times_of(text: str):
    """The first 'HH:MM–HH:MM' (or a lone 'HH:MM') in an event's time line, as (start, end) times, else (None, None)."""
    m = re.search(r"(\d{1,2})[:.](\d{2})(?:\s*[–-]\s*(\d{1,2})[:.](\d{2}))?", text or "")
    if not m:
        return None, None
    a = dt.time(int(m.group(1)), int(m.group(2)))
    b = dt.time(int(m.group(3)), int(m.group(4))) if m.group(3) else None
    return a, b


def vevent(e: dict) -> list[str]:
    """The VEVENT lines for one of our dated events (see write_ics)."""
    return write_ics(e, lines_only=True)


def write_ics(e: dict, lines_only=False):
    """A calendar file for one of our dated events (site/calendar/<id>.ics). Returns its path, or "" if undated."""
    d = date_of(e.get("date"))
    if not d:
        return [] if lines_only else ""
    a, b = times_of(e.get("time", ""))
    ics_esc = lambda s: re.sub(r"([,;\\])", r"\\\1", s).replace("\n", "\\n")
    if a:   # local UK time, with the zone named so calendars convert it
        start = f";TZID=Europe/London:{dt.datetime.combine(d, a):%Y%m%dT%H%M%S}"
        end = f";TZID=Europe/London:{dt.datetime.combine(d, b or (dt.datetime.combine(d, a) + dt.timedelta(hours=1)).time()):%Y%m%dT%H%M%S}"
    else:   # all day
        last = date_of(e.get("end")) or d
        start, end = f";VALUE=DATE:{d:%Y%m%d}", f";VALUE=DATE:{last + dt.timedelta(days=1):%Y%m%d}"
    anchor = e.get("id") or e["slug"]
    summary = re.sub(r"\s+", " ", re.sub(r"[*_\[\]]|\(http[^)]*\)", "", e["body"].split("\n\n")[0]))[:600]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CIYNN//website//EN", "CALSCALE:GREGORIAN",
             "BEGIN:VEVENT", f"UID:{anchor}@ciynn.github.io", f"DTSTAMP:{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}",
             f"DTSTART{start}", f"DTEND{end}", f"SUMMARY:{ics_esc(e['title'])}",
             f"LOCATION:{ics_esc(e.get('place', ''))}", f"DESCRIPTION:{ics_esc(summary)}",
             f"URL:{CFG['base_url']}events#{anchor}", "END:VEVENT", "END:VCALENDAR"]
    if lines_only:
        return lines[4:-1]
    path = f"calendar/{anchor}.ics"
    write_calendar_file(path, lines)
    return path


def write_calendar_file(path: str, lines: list[str], name: str = ""):
    (OUT / "calendar").mkdir(parents=True, exist_ok=True)
    if name:
        lines = lines[:4] + [f"X-WR-CALNAME:{name}", "X-WR-TIMEZONE:Europe/London"] + lines[4:]
    fold = lambda s: "\r\n ".join(s[i:i + 70] for i in range(0, len(s), 70))   # calendar lines stay short
    (OUT / path).write_text("\r\n".join(fold(x) for x in lines) + "\r\n", encoding="utf-8", newline="")


def calendar_page(own: list[dict], events: list[dict], confs: list[dict]) -> str:
    """calendar.html: a month grid of our events, UK events and conferences. site.js shows one month at a time
    (starting with this one) with previous and next buttons; without JavaScript every month is shown in turn.
    Phones get a list of each month's days under a compact grid."""
    entries = []   # (start, end, kind, title, url, where)
    for e in own:
        d = date_of(e.get("date"))
        if d:
            entries.append((d, date_of(e.get("end")) or d, "ours", e["title"], f"events.html#{e.get('id') or e['slug']}", e.get("place", "")))
    seen = set()
    for kind, items in (("event", events), ("conf", confs)):
        for e in items:
            s, f = dt.date.fromisoformat(e["start"]), dt.date.fromisoformat(e["end"])
            key = (re.sub(r"\W", "", e["title"].lower()), s)
            if key in seen or f < TODAY:
                continue
            seen.add(key)
            entries.append((s, f, kind, e["title"], e["url"], e.get("location", "")))
    entries.sort(key=lambda x: (x[0], x[2] != "ours", x[3]))
    first = TODAY.replace(day=1)
    last_end = max((x[1] for x in entries), default=TODAY)
    months = []
    m = first
    while m <= last_end and len(months) < 12:
        months.append(m)
        m = (m + dt.timedelta(days=32)).replace(day=1)
    label = {"ours": "Our event", "event": "UK event", "conf": "Conference"}

    def on(day):
        return [x for x in entries if x[0] <= day <= x[1]]

    blocks = []
    for i, m in enumerate(months):
        nxt = (m + dt.timedelta(days=32)).replace(day=1)
        start = m - dt.timedelta(days=m.weekday())                 # weeks start on Monday
        cells, day = [], start
        while day < nxt or day.weekday() != 0:
            todays = on(day)
            inside = day.month == m.month
            cls = " ".join(c for c in ("out" if not inside else "", "today" if day == TODAY else "",
                                       "past" if day < TODAY else "", "has" if todays and inside else "") if c)
            chips = ""
            if inside:
                shown = todays[:3]
                chips = "".join(
                    f'<a class="cal-ev k-{k}" data-kind="{k}" href="{esc(u)}"{ext(u)} title="{esc(t)}{" · " + esc(w) if w else ""}">'
                    f'{esc(t)}</a>' for s_, f_, k, t, u, w in shown)
                if len(todays) > 3:
                    chips += f'<span class="cal-more">+{len(todays) - 3} more</span>'
                dots = "".join(f'<i class="k-{k}" data-kind="{k}"></i>' for k in sorted({x[2] for x in todays}, key="ours event conf".split().index))
                chips += f'<span class="cal-dots" aria-hidden="true">{dots}</span>' if dots else ""
            cells.append(f'<div class="cal-day {cls}"{" aria-hidden=\"true\"" if not inside else ""}>'
                         f'<span class="cal-n">{day.day}</span>{chips}</div>')
            day += dt.timedelta(days=1)
        # the month as a list, for phones and screen readers: each entry once, on its first day in this month
        items = [x for x in entries if x[0] < nxt and x[1] >= m]
        agenda = "".join(
            f'<li data-kind="{k}"><span class="cal-when">{max(s_, m).day} {max(s_, m):%b}'
            f'{"–" + str(f_.day) + " " + f_.strftime("%b") if f_ > s_ else ""}</span>'
            f'<a class="k-{k}" href="{esc(u)}"{ext(u)}>{esc(t)}</a><span class="cal-kind">{label[k]}{" · " + esc(w) if w else ""}</span></li>'
            for s_, f_, k, t, u, w in items) or '<li class="cal-none">Nothing listed yet.</li>'
        heads = "".join(f"<span>{d}</span>" for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"))
        blocks.append(f'''<section class="cal-month" data-month="{m:%Y-%m}" aria-labelledby="cal-{m:%Y-%m}">
  <div class="cal-bar"><button type="button" class="cal-prev" data-cal-step="-1" aria-label="Previous month"{" disabled" if i == 0 else ""}>‹</button>
    <h2 id="cal-{m:%Y-%m}">{m:%B %Y}</h2>
    <button type="button" class="cal-next" data-cal-step="1" aria-label="Next month"{" disabled" if i == len(months) - 1 else ""}>›</button></div>
  <div class="cal-grid" aria-hidden="true"><div class="cal-heads">{heads}</div><div class="cal-days">{"".join(cells)}</div></div>
  <ul class="cal-agenda">{agenda}</ul>
</section>''')
    feed = f"{CFG['base_url']}calendar/ciynn.ics"
    webcal = "webcal://" + feed.split("://", 1)[1]
    keys = "".join(f'<label class="cal-key"><input type="checkbox" checked data-cal-kind="{k}"> <i class="k-{k}"></i> {v}s</label>'
                   for k, v in label.items())
    body = page_head("Calendar", "Our events, UK events and conferences, month by month.", tabs_for="calendar.html")
    body += f"""
<section class="section"><div class="wrap cal" data-cal>
  <div class="cal-tools"><fieldset class="cal-keys"><legend class="small muted">Show</legend>{keys}</fieldset>
    <div class="cal-sub"><a class="btn btn-line" href="{webcal}">Subscribe to our events</a>
      <a class="small" href="calendar/ciynn.ics" download>or download the file</a></div></div>
  {"".join(blocks)}
  <p class="small muted cal-note">Subscribing adds our own events to your calendar app (Outlook, Google, Apple), and it keeps itself
    up to date. Other organisations' events link to their pages: check there before booking.</p>
</div></section>"""
    # the subscription feed: every dated event of ours, past and future
    ev_lines = [x for e in own for x in vevent(e)]
    write_calendar_file("calendar/ciynn.ics", ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CIYNN//website//EN", "CALSCALE:GREGORIAN"]
                        + ev_lines + ["END:VCALENDAR"], name=CFG["short"] + " events")
    return body


def past_card(e: dict) -> str:
    """One of our past events: photo (if any), date and title, smaller than the upcoming cards."""
    d = date_of(e.get("date"))
    img = (f'<img src="images/{esc(e["image"])}" alt="{esc(e.get("image_alt", ""))}" loading="lazy" decoding="async">'
           if e.get("image") else f'<div class="ph" aria-hidden="true">{LOGO}</div>')
    return (f'<article class="past">{img}<div><time datetime="{d.isoformat()}">{fmt(d, False)}</time>'
            f'<h3>{esc(e["title"])}</h3>{f"<p class=\"small muted\">{esc(e["speaker"])}</p>" if e.get("speaker") else ""}</div></article>')


def own_event_row(e: dict, full: bool) -> str:
    d = date_of(e.get("date"))
    deadline = date_of(e.get("deadline"))
    signup = e.get("signup", "")
    key = e.get("id") or e["slug"]
    if signup == "form":                                   # our own form page, or an email if the form server is off
        href = f"signup-{key}.html" if forms_api() else f"mailto:{CFG['email']}?subject={urllib.parse.quote(e['title'])}"
    else:
        href = f"mailto:{CFG['email']}" if signup == "mailto" else signup
    facts = []
    end = date_of(e.get("end")) or d
    if d:
        facts.append(("When", f"{span(d, end) if end and end != d else fmt(d)}{', ' + esc(e['time']) if e.get('time') else ''}"))
    else:
        facts.append(("When", "Date to be confirmed"))
    for key, label in (("place", "Where"), ("speaker", "Speaker"), ("who", "Who can come")):
        if e.get(key):
            facts.append((label, esc(e[key])))
    if deadline:
        facts.append(("Entries close", fmt(deadline)))
    dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in facts)
    label = e.get("signup_label") or ("Sign up" if d else "Register interest")
    button = f'<a class="btn btn-navy" href="{esc(href)}"{ext(href)}>{esc(label)}</a>' if href else ""
    if deadline and deadline < TODAY:                      # entries or sign-up have closed
        button = f'<span class="closed">{"Entries" if "entr" in (label + e["body"]).lower() else "Sign-up"} closed</span>'
    elif deadline == TODAY and href:
        button += '<span class="closing">Closes today</span>'
    ics = write_ics(e)
    if ics:
        button += f'<a class="btn btn-line" href="{ics}" download>Add to calendar</a>'
    anchor = e.get("id") or e["slug"]
    paras = [x for x in re.split(r"\n\s*\n", e["body"].strip()) if x.strip()]
    if full and len(paras) > 1:
        rest = markdown("\n\n".join(paras[1:]))
        body = (f'<div class="prose">{markdown(paras[0])}</div><details class="more"><summary><span>Read more</span></summary>'
                f'<div class="prose">{rest}</div></details>')
    elif full:
        body = f'<div class="prose">{markdown(e["body"])}</div>'
    else:
        body = f'<p class="muted">{inline(e["body"].split(chr(10))[0])}</p>'
    # optional photo across the top of the card: image (file in content/images/), image_alt, image_credit, image_link, image_fit
    fig = ""
    if e.get("image"):
        credit = esc(e.get("image_credit", ""))
        if credit and e.get("image_link"):
            credit = f'<a href="{esc(e["image_link"])}"{ext(e["image_link"])}>{credit}</a>'
        # image_fit: banner shows the whole picture (a poster or banner with text) instead of cropping it to a strip
        banner = " banner" if e.get("image_fit") == "banner" else ""
        fig = (f'<figure class="ev-img{banner}"><img src="images/{esc(e["image"])}" alt="{esc(e.get("image_alt", ""))}" loading="lazy" decoding="async">'
               f'{f"<figcaption>{credit}</figcaption>" if credit else ""}</figure>')
    return (f'<article class="feature" id="{esc(anchor)}">{fig}<div class="body">'
            f'<div class="ev-head">{date_box(d, end)}<h3>{esc(e["title"])}</h3></div>{body}<div class="actions">{button}</div></div>'
            f'<div class="side"><dl>{dl}</dl></div></article>')


def ext_row(e: dict, tags: str) -> str:
    if e["end"] < e["start"]:          # some feeds give an end before the start; treat as one day
        e = {**e, "end": e["start"]}
    s, f = dt.date.fromisoformat(e["start"]), dt.date.fromisoformat(e["end"])
    month = "ongoing" if s < TODAY else s.strftime("%Y-%m")
    chips = "".join(f'<span class="org">{esc(o)}</span>' for o in e["org"].split(" / "))
    loc = f'<span>{esc(e["location"])}</span>' if e.get("location") else ""
    field = f'<span>{esc(e["field"])}</span>' if e.get("field") else ""
    deadline = f'<span>Abstracts by {fmt(date_of(e["deadline"]))}</span>' if date_of(e.get("deadline", "")) else ""
    place = f' data-place="{esc(e["place_key"])}"' if e.get("place_key") else ""
    keys = sorted(set(([FIELD_KEYS[e["field"]]] if e.get("field") in FIELD_KEYS else []) + interests_of(e["title"] + " " + e.get("category", ""), e["org"])))
    place += f' data-fields="{" ".join(keys)}"' if keys else ""
    return (f'<article class="row" data-month="{month}" data-end="{e['end']}" data-tags="{esc(tags)}"{place}>{date_box(s, f)}<div>'
            f'<h3><a href="{esc(e["url"])}"{ext(e["url"])}>{esc(e["title"])}</a></h3>'
            f'<div class="meta">{chips}<span>{span(s, f)}</span>{loc}{field}{deadline}</div></div></article>')


def grouped(rows: list[tuple[dict, str]]) -> str:
    out, month = [], None
    for e, tags in rows:
        s = dt.date.fromisoformat(e["start"])
        m = "ongoing" if s < TODAY else s.strftime("%Y-%m")
        if m != month:
            out.append(f'<h3 class="month" data-month-head="{m}">{"Running now" if m == "ongoing" else s.strftime("%B %Y")}</h3>')
            month = m
        out.append(ext_row(e, tags))
    return "\n".join(out)


def org_codes(org: str) -> list[str]:
    codes = []
    for part in org.split(" / "):
        codes += {"NI YGN": ["NI", "YGN"], "WiN UK": ["WiN"]}.get(part, [part])
    return codes


ORG_FILTERS = [("NI", "Nuclear Institute"), ("YGN", "YGN"), ("SRP", "SRP"), ("WiN", "WiN UK"),
               ("IPEM", "IPEM"), ("IOP", "IOP"), ("NIA", "NIA")]


# Resources: the question each group answers, and a line on what's in it
RES_GROUPS = {
    "Law and regulation": ("What does UK law require?", "The regulations for work with radiation and for nuclear sites, and the official guidance on meeting them."),
    "International standards": ("What do the international bodies recommend?", "The principles and dose limits that national rules are built on."),
    "Medical": ("Working with patients?", "The rules for medical exposures and for giving radioactive substances to people."),
    "Policy and strategy": ("Where is UK nuclear heading?", "Plans for new nuclear power, fuel, waste, decommissioning and fusion."),
    "Data and tools": ("Need a number?", "Databases and programs for nuclear data, power reactors and stopping powers."),
}


def chips(options, label, every) -> str:
    """The filter for a list: a drop-down of the options, with "every" first."""
    o = f'<option value="all">{esc(every)}</option>' + "".join(f'<option value="{esc(k)}">{esc(v)}</option>' for k, v in options)
    return f'<label class="pick"><span class="small muted">{esc(label)}</span><select data-filter>{o}</select></label>'


# ---- nuclear news from other sites (scrape_news.py), laid out like a news front page
# Pictures for stories whose feed has none: our own licensed photos, by topic (file, credit)
PHOTO_CREDITS = {   # file: (what it shows, author, licence, licence deed, source page)
    "events/jet_vessel.jpg": ("Inside JET", "EUROfusion", "CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/",
                              "https://commons.wikimedia.org/wiki/File:JET_vessel_internal_view.jpg"),
    "events/w7x_stellarator.jpg": ("Wendelstein 7-X", "Gwurden", "CC BY-SA 3.0", "https://creativecommons.org/licenses/by-sa/3.0/",
                                   "https://commons.wikimedia.org/wiki/File:W7-X_Stellarator_Experiment.jpg"),
    "events/sellafield.jpg": ("Sellafield", "Reading Tom", "CC BY 2.0", "https://creativecommons.org/licenses/by/2.0/",
                              "https://commons.wikimedia.org/wiki/File:Sellafield.jpg"),
    "events/sizewell_b.jpg": ("Sizewell B", "John Brodrick", "CC BY-SA 3.0", "https://creativecommons.org/licenses/by-sa/3.0/",
                              "https://commons.wikimedia.org/wiki/File:Sizewell_B.jpg"),
    "events/hpge_detector.jpg": ("Germanium detector", "Bibric02", "CC0", "https://creativecommons.org/publicdomain/zero/1.0/",
                                 "https://commons.wikimedia.org/wiki/File:Frosted_cryostat_of_a_High-Purity_Germanium_(HPGe)_detector.jpg"),
    "news/vogtle_construction.jpg": ("Vogtle 3 and 4 under construction", "Charles C Watson Jr", "CC BY-SA 3.0", "https://creativecommons.org/licenses/by-sa/3.0/",
                  "https://commons.wikimedia.org/wiki/File:Construction_at_Vogtle_Nuclear_Plant.jpg"),
    "news/rooppur.jpg": ("Rooppur, Bangladesh", "Md. Sakibul Hasan", "CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/",
                  "https://commons.wikimedia.org/wiki/File:Cooling_Tower_of_Rooppur_Nuclear_Power_Plant.jpg"),
    "news/torness.jpg": ("Torness", "Richard West", "CC BY-SA 2.0", "https://creativecommons.org/licenses/by-sa/2.0/",
                  "https://commons.wikimedia.org/wiki/File:Coastal_East_Lothian_,_Torness_Nuclear_Power_Station_-_geograph.org.uk_-_4065823.jpg"),
    "news/watts_bar.jpg": ("Watts Bar, Tennessee", "David Ratledge", "CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/",
                  "https://commons.wikimedia.org/wiki/File:Watts_Bar_Nuclear_Plant_Cooling_Towers_-_Rhea_County,_Tennessee_-_March_15,_2015.jpg"),
    "news/vogtle_inspectors.jpg": ("Inspectors at Vogtle 4", "Nuclear Regulatory Commission", "CC BY 2.0", "https://creativecommons.org/licenses/by/2.0/",
                  "https://commons.wikimedia.org/wiki/File:-OntheJob_-_NRC_Inspectors_at_Vogtle_Unit_4_(53122973316).jpg"),
    "news/olkiluoto_ilw_silo.jpg": ("Intermediate-level waste silo, Olkiluoto", "Antti Leppänen", "CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/",
                  "https://commons.wikimedia.org/wiki/File:Intermediate_level_waste_silo_VLJ_repository.jpg"),
    "news/olkiluoto_llw_silo.jpg": ("Low-level waste silo, Olkiluoto", "Antti Leppänen", "CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/",
                  "https://commons.wikimedia.org/wiki/File:Low-level_waste_silo_of_the_Olkiluoto_Nuclear_Power_Plant_VLJ_repository.jpg"),
    "news/disposal_canister.jpg": ("Copper disposal canister, Finland", "kallerna", "Public domain", "",
                  "https://commons.wikimedia.org/wiki/File:Loppusijoituskapseli.jpg"),
    "news/dounreay.jpg": ("Dounreay", "Geni", "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/",
                  "https://commons.wikimedia.org/wiki/File:Dounreay_nuclear_2016.JPG"),
    "news/dounreay_coast.jpg": ("Dounreay from the coast", "Gerd Eichmann", "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/",
                  "https://commons.wikimedia.org/wiki/File:Caithness-12-Dounreay-2009-gje.jpg"),
    "news/chapelcross.jpg": ("Chapelcross after its cooling towers came down", "James T M Towill", "CC BY-SA 2.0", "https://creativecommons.org/licenses/by-sa/2.0/",
                  "https://commons.wikimedia.org/wiki/File:Chapelcross_Nuclear_Power_Station_-_After_Cooling_Tower_Demolition_-_geograph.org.uk_-_3848535.jpg"),
    "news/bradwell.jpg": ("Bradwell", "Tim Sheerman-Chase", "CC BY 2.0", "https://creativecommons.org/licenses/by/2.0/",
                  "https://commons.wikimedia.org/wiki/File:Bradwell_nuclear_power_station_UK_2013_A.jpg"),
    "news/jet_1991.jpg": ("JET in 1991", "EFDA JET", "CC BY-SA 3.0", "https://creativecommons.org/licenses/by-sa/3.0/",
                  "https://commons.wikimedia.org/wiki/File:The_JET_magnetic_fusion_experiment_in_1991.jpg"),
    "news/rf_components.jpg": ("Microwave components for fusion heating", "Oak Ridge National Laboratory", "CC BY 2.0", "https://creativecommons.org/licenses/by/2.0/",
                  "https://commons.wikimedia.org/wiki/File:High_power_microwave_components_(41767824742).jpg"),
    "news/pet_ct.jpg": ("PET-CT scanner", "Partynia", "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/",
                  "https://commons.wikimedia.org/wiki/File:PET-CT-Philips.jpg"),
    "news/daresbury_lab.jpg": ("Accelerator lab, Daresbury", "Mystery Ray", "CC0", "https://creativecommons.org/publicdomain/zero/1.0/",
                  "https://commons.wikimedia.org/wiki/File:Accelerator_part,_Daresbury_Laboratory.jpg"),
    "news/daresbury_tower.jpg": ("Daresbury Laboratory", "Mystery Ray", "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/",
                  "https://commons.wikimedia.org/wiki/File:Daresbury_Laboratory,_showing_Daresbury_Tower.jpg"),
    "news/westminster.jpg": ("Palace of Westminster", "Grizzlyil", "CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/",
                  "https://commons.wikimedia.org/wiki/File:Big_Ben_and_the_Palace_of_Westminster_at_Blue_Hour.jpg"),
    "news/trawsfynydd.jpg": ("Trawsfynydd", "Llywelyn2000", "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/",
                  "https://commons.wikimedia.org/wiki/File:Llyn_ac_atomfa_Trawsfynydd_(nuclear_plant),_Gwynedd,_Parc_Cenedlaethol_Eryri_(National_Park),_Wales_01.jpg"),
    "news/doel.jpg": ("Doel, Belgium", "Trougnouf", "CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/",
                  "https://commons.wikimedia.org/wiki/File:De_Molen_(windmill)_and_the_nuclear_power_plant_cooling_tower_in_Doel,_Belgium_(DSCF3859).jpg"),
    "news/cooling_towers.jpg": ("Cooling towers", "Vsatinet", "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/",
                  "https://commons.wikimedia.org/wiki/File:Cooling_towers_of_a_nuclear_power_plant.jpg"),
    "about/james_chadwick.jpg": ("Sir James Chadwick, c. 1945", "Los Alamos National Laboratory", "public domain", "",
                                 "https://commons.wikimedia.org/wiki/File:James_Chadwick.jpg"),
}


assert all(all(ord(c) < 0x250 for c in v[1]) for v in PHOTO_CREDITS.values()), "write photo credits in Latin letters"


def photo_credit(f: str) -> str:
    """A credit line for one of our licensed photos: what it is, who took it, the licence and where it came from."""
    what, who, lic, deed, src = PHOTO_CREDITS[f]
    lic_html = f'<a href="{deed}"{ext(deed)}>{lic}</a>' if deed else lic
    return f'{esc(what)}: <a href="{src}"{ext(src)}>{esc(who)}</a>, {lic_html}'


NEWS_PHOTOS = {   # a story takes a photo from its first topic's pool not already on the page, then from "" (general)
    "fusion": ["events/jet_vessel.jpg", "events/w7x_stellarator.jpg", "news/jet_1991.jpg", "news/rf_components.jpg"],
    "waste": ["events/sellafield.jpg", "news/dounreay.jpg", "news/dounreay_coast.jpg", "news/chapelcross.jpg", "news/bradwell.jpg",
              "news/trawsfynydd.jpg", "news/olkiluoto_ilw_silo.jpg", "news/olkiluoto_llw_silo.jpg", "news/disposal_canister.jpg"],
    "new-build": ["events/sizewell_b.jpg", "news/vogtle_construction.jpg", "news/rooppur.jpg", "news/torness.jpg",
                  "news/watts_bar.jpg", "news/vogtle_inspectors.jpg"],
    "skills": ["news/daresbury_lab.jpg", "news/daresbury_tower.jpg", "news/vogtle_inspectors.jpg", "events/hpge_detector.jpg"],
    "medicine": ["events/hpge_detector.jpg", "news/pet_ct.jpg"],
    "policy": ["news/westminster.jpg"],
    "": ["news/cooling_towers.jpg", "news/doel.jpg", "news/watts_bar.jpg", "news/torness.jpg", "news/rooppur.jpg",
         "events/sizewell_b.jpg", "news/daresbury_lab.jpg", "events/hpge_detector.jpg"],
}


def news_rank(s: dict) -> float:
    """How prominently to show a story: newer, UK, careers and fusion first; a picture helps."""
    age = (TODAY - date_of(s["date"])).days
    t = s.get("topics", [])
    score = -age / 4 + 2 * (s["region"] == "uk") + 1.5 * ("skills" in t)
    score += 1.0 * ("fusion" in t) + 0.5 * bool(t)
    if re.match(r"update \d+", s["title"], re.I):       # numbered statements in a long series
        score -= 3
    return score


_PICS_SHOWN = set()                                      # photos already on the page being built: none shown twice


def news_pics_reset():
    _PICS_SHOWN.clear()


def pick_pic(s: dict, show: bool = True) -> str:
    """A photo for a story: from its topics' pools first, then the general pool, then any, skipping photos already on
    the page. Where a pool starts depends on the story's link, so a story keeps its photo from one build to the next."""
    if s.get("_pic"):
        return s["_pic"]
    pools = [NEWS_PHOTOS[k] for k in s.get("topics", []) if k in NEWS_PHOTOS] + [NEWS_PHOTOS[""]]
    pools.append(sorted({f for pl in NEWS_PHOTOS.values() for f in pl}))
    start = int(hashlib.sha256(s["url"].encode()).hexdigest()[:8], 16)
    order = [pl[(start + i) % len(pl)] for pl in pools for i in range(len(pl))]
    f = next((f for f in order if f not in _PICS_SHOWN), order[0])
    if show:
        _PICS_SHOWN.add(f)
        s["_pic"] = f
    return f


def news_pic(s: dict, n: int = 0, size: str = "") -> str:
    """One of our own licensed topic photos, with its credit. Publishers' pictures are not shown: they aren't ours to use."""
    f = pick_pic(s)
    return (f'<figure class="story-img{size}"><img src="images/{f}" alt="" loading="lazy" decoding="async">'
            f'<figcaption>{photo_credit(f)}</figcaption></figure>')


def news_kicker(s: dict, names: dict) -> str:
    topic = f'<span class="topic">{esc(names[s["topics"][0]])}</span>' if s.get("topics") else ""
    d = date_of(s["date"])
    short = d.strftime("%d %b %Y").lstrip("0")                # short, so topic and date fit on one line
    return f'<p class="kicker">{topic}<time datetime="{d.isoformat()}">{short}</time></p>'


def news_preview(s: dict, names: dict) -> str:
    """Attributes on a headline link for the preview that opens when it's clicked (site.js): the source is shown there,
    not on the card. Without JavaScript the link just goes to the story."""
    f = pick_pic(s, show=False)
    img, credit = "images/" + f, "{0}: {1}, {2}".format(*PHOTO_CREDITS[f][:3])
    topics = ", ".join(names[k] for k in s.get("topics", []))
    return (f' data-preview data-source="{esc(s["source"])}" data-date="{esc(fmt(date_of(s["date"]), False))}"'
            f' data-place="{esc(s.get("place", ""))}" data-topics="{esc(topics)}" data-img="{esc(img)}" data-credit="{esc(credit)}"')


def news_story(s: dict, names: dict, cls: str = "", pic: bool = True, n: int = 0) -> str:
    fields = " ".join(interests_of(s["title"]))
    return (f'<article class="story{cls}" data-fields="{esc(fields)}">{news_pic(s, n) if pic else ""}'
            f'<div class="story-text">{news_kicker(s, names)}'
            f'<h3><a href="{esc(s["url"])}"{ext(s["url"])}{news_preview(s, names)} data-fields="{esc(fields)}" data-kind="news" data-org="{esc(s["source"])}" '
            f'data-region="{esc(s["region"])}">{esc(s["title"])}</a></h3></div></article>')


def news_front(stories: list[dict], network_cards: str) -> str:
    """The News page below its heading: top stories, the network's own news, picks for you, topic sections, all headlines."""
    import scrape_news as sn
    names = {k: v for k, v, _ in sn.TOPICS}
    parts = []
    used = set()
    news_pics_reset()
    for s in stories:
        s.pop("_pic", None)
    if stories:
        ranked = sorted(stories, key=news_rank, reverse=True)
        lead = next((s for s in ranked if s.get("image")), ranked[0])
        others = [s for s in ranked if s is not lead]
        side, more = others[:4], others[4:7]          # four beside the lead, three more headlines under it
        used = {id(s) for s in [lead] + side + more}
        parts.append(f"""
<section class="section news-top-band"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Top stories</h2><a href="#all-news">News on the map</a></div>
  <div class="news-top"><div class="lead">{news_story(lead, names, " lead-story")}<div class="rail-list lead-more">{"".join(news_story(s, names, " text", pic=False) for s in more)}</div></div>{"".join(news_story(s, names, " side", n=i + 1) for i, s in enumerate(side))}</div>
</div></section>""")
    parts.append(f"""
<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}From the network</h2></div>
  {f'<div class="posts">{network_cards}</div>' if network_cards else '<p class="note">No news from the network yet.</p>'}
  <p class="small muted personalise" data-foryou-invite>Want news picked for you? <a href="for-you.html">Choose your interests</a>: they stay in your browser.</p>
</div></section>""")
    if not stories:
        return "".join(parts)
    parts.append(f"""
<section class="section foryou-home hidden" data-foryou-home><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Picked for you</h2><a href="for-you.html">Change what you see</a></div>
  <div class="list" data-suggestions data-kinds="news" data-limit="6"></div>
</div></section>""")
    # topic sections: a picture story and a few more headlines each; a story appears in one section at most
    sections = [("UK nuclear", lambda s: s["region"] == "uk"), ("Fusion", lambda s: "fusion" in s["topics"]),
                ("Skills and careers", lambda s: "skills" in s["topics"]),
                ("New reactors and SMRs", lambda s: "new-build" in s["topics"]),
                ("Decommissioning and waste", lambda s: "waste" in s["topics"]),
                ("Around the world", lambda s: s["region"] == "world")]
    n = 0
    for title, keep in sections:
        pick = [s for s in sorted(stories, key=news_rank, reverse=True) if keep(s) and id(s) not in used][:5]
        if len(pick) < 3:
            continue
        main_story = next((s for s in pick if s.get("image")), pick[0])
        rest = [s for s in pick if s is not main_story]
        used |= {id(s) for s in pick}
        n += 1
        parts.append(f"""
<section class="section news-rail"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}{esc(title)}</h2></div>
  <div class="rail">{news_story(main_story, names, " rail-main", n=n)}<div class="rail-list">{"".join(news_story(s, names, " text", pic=False) for s in rest)}</div></div>
</div></section>""")
    # the map, with the stories for a place listed under it once its dot is chosen
    out, month = [], None
    for s in stories:
        d = date_of(s["date"])
        m = d.strftime("%Y-%m")
        if m != month:
            out.append(f'<h3 class="month" data-month-head="{m}">{d.strftime("%B %Y")}</h3>')
            month = m
        tags = " ".join([s["region"]] + s.get("topics", []))
        topics = "".join(f"<span>{esc(names[k])}</span>" for k in s.get("topics", []))
        fields = " ".join(interests_of(s["title"]))
        place = f' data-place="{geomap.place_key(s["place"])}"' if s.get("place") else ""
        where = f'<span class="where">{esc(s["place"])}</span>' if s.get("place") else ""
        out.append(f'<article class="row" data-month="{m}" data-tags="{esc(tags)}" data-fields="{esc(fields)}"{place}>{date_box(d)}<div>'
                   f'<h3><a href="{esc(s["url"])}"{ext(s["url"])}{news_preview(s, names)}>{esc(s["title"])}</a></h3>'
                   f'<div class="meta">{where}{topics}</div></div></article>')
    points: dict[str, list] = {}
    for s in stories:
        if s.get("place"):
            points.setdefault(s["place"], [s["lat"], s["lon"], 0])[2] += 1
    mapped = sum(v[2] for v in points.values())
    sources = sorted({name for name, _, _ in sn.FEEDS})
    parts.append(f"""
<section class="section" id="all-news"><div class="wrap news-map" data-filter-list>
  <div class="sec-head"><h2>{TRAIL}News on the map</h2></div>
  {f"""<figure class="map">{geomap.map_svg(points, "story", "where the news is from", facilities=False, target="#news-list",
                                                                views=dict(UK=(-8.5, 49.8, 2.0, 59.7)), max_zoom=24, marker_exp=0.85)}
    <figcaption class="small muted">{mapped} stories by where they happened: select a dot to see them.
      Places are read from each headline, so a few may be missing or approximate. Map: Natural Earth.</figcaption></figure>""" if points else ""}
  <p class="place-note hidden" id="news-list" data-place-note>Showing news from <strong data-place-name></strong>.
    <button type="button" class="link-btn" data-place-clear>Show everywhere</button></p>
  {"".join(out)}
</div></section>
<dialog class="story-dialog" data-story-dialog aria-labelledby="story-dialog-title">
  <figure class="story-img hidden" data-sd-fig><img alt="" referrerpolicy="no-referrer" data-sd-img><figcaption class="hidden" data-sd-credit></figcaption></figure>
  <div class="sd-body">
    <p class="kicker"><span class="topic" data-sd-topics></span><span data-sd-date></span><span data-sd-place></span></p>
    <h2 id="story-dialog-title" data-sd-title></h2>
    <p class="sd-source">From <strong data-sd-source></strong></p>
    <div class="actions"><a class="btn btn-navy" data-sd-link target="_blank" rel="noopener noreferrer">Read the full story</a>
      <button type="button" class="btn btn-line" data-sd-close>Close</button></div>
  </div>
</dialog>""")
    return "".join(parts)


def build(scraped: list[dict], errors: dict, found_opps: list[dict] | None = None, found_news: list[dict] | None = None):
    import scrape_events as se

    own = load("events")
    own_up = sorted([e for e in own if (date_of(e.get("date")) or date_of(e.get("deadline")) or TODAY) >= TODAY],
                    key=lambda e: date_of(e.get("date")) or date_of(e.get("deadline")) or dt.date.max)
    own_past = sorted([e for e in own if date_of(e.get("date")) and date_of(e["date"]) < TODAY],
                      key=lambda e: e["date"], reverse=True)
    news = sorted(load("news"), key=lambda n: n.get("date", ""), reverse=True)
    articles = sorted(load("articles"), key=lambda n: n.get("date", ""), reverse=True)
    ours = [o for o in load("opportunities") if (date_of(o.get("closes")) or dt.date.max) >= TODAY]
    have = {(o.get("url") or "").rstrip("/") for o in ours}
    found = [o for o in (found_opps or []) if o["url"].rstrip("/") not in have and date_of(o.get("closes")) and date_of(o["closes"]) >= TODAY]
    opps = sorted(ours + found, key=lambda o: o.get("closes") or "9999")

    # events (membership groups) and conferences (IAEA, conference-like events, and the committee's list)
    is_conf_org = lambda e: e["org"].split(" / ")[0] in se.CONFERENCE_ORGS
    events = [e for e in scraped if not is_conf_org(e)]
    confs = [dict(e) for e in scraped if is_conf_org(e) or CONF_WORDS.search(e["title"])]
    added = CONTENT / "conferences.csv"
    if added.exists():
        for r in csv.DictReader(added.open(encoding="utf-8-sig")):
            s, f = date_of(r.get("start")), date_of(r.get("end")) or date_of(r.get("start"))
            if s and f and f >= TODAY and r.get("title") and r.get("url"):
                confs.append({"org": r.get("organiser") or "Added by us", "title": r["title"], "start": s.isoformat(),
                              "end": f.isoformat(), "location": r.get("location", ""), "url": r["url"],
                              "field": r.get("field") or "", "deadline": r.get("deadline", "")})
    for c in confs:
        c["field"] = c.get("field") or (ORG_FIELD.get(c["org"]) if c["org"] in ORG_FIELD and not re.search(FIELDS[1][1], c["title"], re.I) else field_of(c["title"], c["org"]))
    confs.sort(key=lambda e: (e["start"], e["title"]))

    # where they are: one dot per place on the world map
    geo = geomap.geocode_all({c["location"] for c in confs if c.get("location")}, se.get)
    points: dict[str, list] = {}
    for c in confs:
        g = geo.get(c.get("location", ""))
        if g:
            c["place_key"] = geomap.place_key(g[2])
            points.setdefault(g[2], [g[0], g[1], 0])[2] += 1
    unmapped = sum(1 for c in confs if not c.get("place_key"))
    series = list(csv.DictReader((CONTENT / "conference_series.csv").open(encoding="utf-8-sig")))

    for e in own:                                          # sign-up and entry forms for our events
        if e.get("signup") == "form" and forms_api():
            event_form_page(e)

    # ---- home
    own_row = own_event_row(own_up[0], full=False) if own_up else ""
    next_events = [e for e in events if e["start"] >= TODAY.isoformat()][:8]
    ext_next = "\n".join(ext_row(e, "") for e in next_events)
    shown = {re.sub(r"\W", "", e["title"].lower()) for e in next_events}      # don't list the same thing twice

    def near(c):   # the UK and Europe only on the home page; the rest are on the conferences page
        g = geo.get(c.get("location", ""))
        return region_of(g[2].split(", ")[-1] if g else "", c.get("location", "")) in ("uk", "europe", "online")
    conf_next = "\n".join(ext_row(e, "") for e in [e for e in confs if e["start"] >= TODAY.isoformat()
                                                   and re.sub(r"\W", "", e["title"].lower()) not in shown and near(e)][:3])
    news_cards = "".join(post_card(n, "news") for n in news[:3])
    import scrape_news as sn
    topic_names = {k: v for k, v, _ in sn.TOPICS}
    top_news = sorted(found_news or [], key=news_rank, reverse=True)[:4]
    news_pics_reset()
    for s in top_news:
        s.pop("_pic", None)
    world_news = "".join(news_story(s, topic_names, " side", n=i + 1) for i, s in enumerate(top_news))
    home = f"""
<section class="hero"><div class="wrap">
  <h1>Nuclear researchers at Liverpool, connected.</h1>
  <p class="lede">A student-led network for PhD students, postdocs and early-career researchers in anything nuclear:
    physics, engineering, chemistry, medicine, policy and beyond. Talks, workshops, site visits and a summer school,
    hosted by the {esc(CFG['host'].split(',')[0])}.</p>
  <div class="actions"><a class="btn btn-gold" href="join.html">Join the network</a><a class="btn btn-line" href="events.html">See what's on</a></div>
</div>{MARK}</section>

<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Coming up</h2><a href="events.html">All our events{f" ({len(own_up)})" if len(own_up) > 1 else ""}</a></div>
  {own_row or '<p class="empty">Our next event will be announced soon. Join the network to hear first.</p>'}
  <p class="small muted personalise" data-foryou-invite>Want suggestions picked for you? <a href="for-you.html">Choose your interests</a>: they stay in your browser.</p>
</div></section>

<section class="section foryou-home hidden" data-foryou-home><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Picked for you</h2><a href="for-you.html">Change what you see</a></div>
  <div class="list" data-suggestions data-limit="5"></div>
</div></section>

<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Across the UK</h2><a href="events.html#digest">All {len(events)} events</a></div>
  <p class="lead-in">Talks, webinars and socials from the UK's nuclear membership groups.</p>
  <div class="list" data-more="3">{ext_next or '<p class="empty">No upcoming events found this week.</p>'}</div>
</div></section>

<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Conferences in the UK and Europe</h2><a href="conferences.html">All {len(confs)} worldwide</a></div>
  <div class="list">{conf_next or '<p class="empty">No upcoming conferences found this week.</p>'}</div>
</div></section>

<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}News</h2><a href="news.html">All news</a></div>
  <div class="posts">{news_cards or '<p class="empty">No news yet.</p>'}</div>
  {f'<h3 class="home-news-head">Across the nuclear world</h3><div class="home-news">{world_news}</div>' if world_news else ''}
</div></section>

<section class="band"><div class="wrap">
  <div><h2>{TRAIL}Could you give a talk?</h2>
    <p>Our members work across radiation detection and protection, fusion, reactor physics, materials,
      decommissioning, nuclear medicine and policy, and they'd love to hear from you. A single talk, a visit or a
      shared opportunity all help, with no commitment beyond that.</p></div>
  <div class="actions"><a class="btn btn-navy" href="partners.html">Work with us</a></div>
</div></section>
"""
    write("index.html", layout("index.html", CFG["name"], home, CFG["tagline"] + " A student-led network hosted by the Chadwick Institute for Nuclear Innovation."))

    # ---- events
    present = {c for e in events for c in org_codes(e["org"])}
    rows = [(e, " ".join(org_codes(e["org"]))) for e in events]
    past = "".join(past_card(e) for e in own_past)
    ev = page_head("Events", "Our own talks and workshops, and what's on across the UK's nuclear membership groups.", tabs_for="events.html")
    ev += f"""
<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Our events</h2><a href="calendar.html">See everything on a calendar</a></div>
  <div class="list" data-gap>{''.join(own_event_row(e, True) for e in own_up) or '<p class="empty">Our next event will be announced soon.</p>'}</div>
</div></section>
{f'<section class="section" id="past"><div class="wrap"><div class="sec-head"><h2>{TRAIL}Past events</h2></div><div class="pasts">{past}</div></div></section>' if past else ''}
<section class="section" id="digest"><div class="wrap" data-filter-list data-fold="3">
  <div class="sec-head"><h2>{TRAIL}Across the UK</h2></div>
  <div class="tools">{chips([(k, v) for k, v in ORG_FILTERS if k in present], "Organisation", "All organisations")}
    <label class="search"><span class="small muted">Search</span><input type="search" data-search placeholder="Title or place"></label></div>
  <p class="count"><span data-shown>{len(events)}</span> events</p>
  {grouped(rows)}
  <p class="empty hidden" data-none>No events match. Try another organisation or clear the search.</p>
</div></section>"""
    write("events.html", layout("events.html", "Events", ev, "Our own events, and upcoming talks, webinars and socials from UK nuclear membership groups.", "events.html"))

    # ---- calendar
    write("calendar.html", layout("calendar.html", "Calendar", calendar_page(own, events, confs),
          "Our events, UK nuclear events and conferences on a month-by-month calendar, with a feed to subscribe to.", "calendar.html"))

    # ---- conferences
    present_f = [f for f, _ in FIELDS if any(c["field"] == f for c in confs)]
    crow = [(c, FIELD_KEYS.get(c["field"], "other")) for c in confs]
    by_field: dict[str, list] = {}
    for s in series:
        by_field.setdefault(s["field"], []).append(s)
    directory = "".join(
        f'<section><h3>{esc(f)}</h3><ul>' + "".join(
            f'<li><a href="{esc(s["url"])}"{ext(s["url"])}>{esc(s["name"])}</a><span>{esc(s["organiser"])}. {esc(s["what"])}</span></li>'
            for s in items) + "</ul></section>" for f, items in by_field.items())
    cf = page_head("Conferences", "Conferences, symposia and schools in nuclear physics, medicine, radiation protection, fusion and energy.", tabs_for="conferences.html")
    cf += f"""
<section class="section"><div class="wrap" data-filter-list>
  <div class="sec-head"><h2>{TRAIL}Upcoming</h2></div>
  <figure class="map">{geomap.map_svg(points)}
    <figcaption class="small muted">{sum(v[2] for v in points.values())} conferences in {len(points)} places: select a dot to see them.
      Map: Natural Earth. Places: GeoNames via Open-Meteo (CC BY 4.0).{" Facilities: Wikidata (CC0)." if geomap.load_facilities() else ""}</figcaption>
    {geomap.facilities_legend()}</figure>
  <div class="tools">{chips([(FIELD_KEYS.get(f, 'other'), f) for f in present_f], "Field", "All fields")}
    <label class="search"><span class="small muted">Search</span><input type="search" data-search placeholder="Title, place or organiser"></label></div>
  <p class="place-note hidden" id="map-list" data-place-note>Showing conferences in <strong data-place-name></strong>.
    <button type="button" class="link-btn" data-place-clear>Show every place</button></p>
  <p class="count"><span data-shown>{len(confs)}</span> conferences</p>
  {grouped(crow)}
  <p class="empty hidden" data-none>Nothing matches. Try another field or clear the search.</p>
</div></section>
<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Conference series by field</h2></div>
  <p class="lead-in">The main recurring meetings in each field.</p>
  <div class="series">{directory}</div>
  <div class="ask"><p><strong>Know a conference we've missed?</strong> Or presenting at one? Tell us and we'll add it.</p>{email_block()}</div>
</div></section>"""
    write("conferences.html", layout("conferences.html", "Conferences", cf, "Upcoming nuclear conferences, symposia and schools by field, and the major conference series.", "conferences.html"))

    # ---- news and articles
    def listing(kind, items, title, intro, empty, extra="", front=None):
        cards = "".join(post_card(i, kind) for i in items)
        body = page_head(title, intro, tabs_for=f"{kind}.html")
        if front:                                   # a page with its own layout (News)
            body += front(cards)
        else:
            body += f'<section class="section"><div class="wrap">{f'<div class="posts">{cards}</div>' if cards else f'<p class="note">{empty}</p>'}</div></section>{extra}'
        write(f"{kind}.html", layout(f"{kind}.html", title, body, intro, f"{kind}.html"))
        for i in items:
            d = date_of(i.get("date"))
            by = f'<p class="byline">By {esc(i["author"])}{", " + esc(i["role"]) if i.get("role") else ""}</p>' if i.get("author") else ""
            crumb = f'<a class="crumb" href="../{kind}.html">{title}</a>'
            head = page_head(esc(i["title"]), f'{fmt(d, False) if d else ""}', crumb)
            post = f'{head}<div class="wrap article">{by}<div class="prose doc">{markdown(i["body"])}</div><p><a href="../{kind}.html">Back to {title.lower()}</a></p></div>'
            write(f"{kind}/{i['slug']}.html", layout(f"{kind}/{i['slug']}.html", i["title"], post, i.get("summary", i["title"]), f"{kind}.html"))

    listing("news", news, "News", "What the network is doing, and the latest nuclear news from the UK and around the world.",
            "No news from the network yet.", front=lambda cards: news_front(found_news or [], cards))
    write_for_us = f"""
<section class="form-band" id="write"><div class="wrap">
  <div class="form-intro"><h2>{TRAIL}Write for us</h2>
    <p>Members can write about their research, a conference or site visit, a placement, or a career path. Aim for
      600 to 1,200 words in plain language, with a picture or two if you have them. The committee reads every piece
      before it goes up and will agree any edits with you.</p></div>
  {mail_form("article", "Article for the website", "Working title", ARTICLE_FIELDS, "Write the email",
             "When your email app opens, attach the article (Word or PDF) and any pictures before you send it.",
             api_send="Send my idea", api_note="No need to attach anything yet: we'll reply by email and you can send the article and pictures then.",
             thanks="We'll reply by email within a week, and you can send us the article and any pictures then.")}
</div></section>"""
    listing("articles", articles, "Articles", "Writing by our members: their research, visits, placements and careers.",
            'No articles yet. <a href="#write">Be the first to write one</a>.', write_for_us)

    # ---- opportunities
    orows = "".join(
        f'<article class="row" data-tags="all">{date_box(date_of(o.get("closes")))}<div>'
        f'<h3><a href="{esc(o.get("url", ""))}"{ext(o.get("url", ""))}>{esc(o["title"])}</a></h3>'
        f'<div class="meta"><span class="org">{esc(o.get("type", "Opportunity"))}</span><span>{esc(o.get("organisation", ""))}</span>'
        f'{f"<span>Closes {fmt(date_of(o["closes"]))}</span>" if date_of(o.get("closes")) else ""}'
        f'{f"<span>via {esc(o["source"])}</span>" if o.get("source") else ""}</div>'
        f'{f"<p class=\"muted small\">{inline(o["body"])}</p>" if o.get("body") else ""}</div></article>' for o in opps)
    op = page_head("Opportunities", "Ways to get involved with the network, and PhD studentships, research posts, fellowships and placements in nuclear fields.")
    # our own roles and schemes: (title, what it is, button label, link)
    mail = lambda subject: f"mailto:{CFG['email']}?subject={urllib.parse.quote(subject)}"
    # our own form pages when the form server is on; otherwise a Microsoft Form link from site.json, or an email
    form = lambda key, subject: role_page_name(key) if forms_api() else (CFG.get("forms", {}).get(key) or mail(subject))
    if forms_api():
        for key, (r_title, r_subject, r_intro, r_fields) in ROLE_FORMS.items():
            form_page(role_page_name(key), r_title, esc(r_intro), "opportunities.html", "Back to opportunities",
                      mail_form(key, r_subject, "Full name", r_fields, "Write the email", api_send="Send",
                                sections={"name": "About you", r_fields[4 if r_fields[3][0] == "status" else 3][0]: "About the role" if "rep" in key or "ambassador" in key else "What you'd like",
                                          "consent": "Finally"}),
                      "opportunities.html", f"{r_title}: Chadwick Institute Young Nuclear Network")
    ours_roles = [
        ("Year reps", "Be the network's voice for your year of study: pass on news, tell us what people want, and help at events.",
         "I'd like to be a year rep", form("year_rep", "Year rep")),
        ("Cohort reps", "In a doctoral cohort such as RAPTOR or SATURN-2? Link your cohort with the network and bring its ideas to the committee.",
         "I'd like to be a cohort rep", form("cohort_rep", "Cohort rep")),
        ("Company ambassadors", "On a placement, internship or industry-funded PhD? Be our link with your company and help set up talks and visits.",
         "I'd like to be an ambassador", form("company_ambassador", "Company ambassador")),
        ("Write for us", "Write about your research, a conference, a site visit or your career path. We'll help you edit it and publish it here.",
         "Pitch an article", "articles.html#write"),
        ("Find me a mentor", "Get matched with someone a few steps ahead of you, in academia or industry, for occasional career conversations.",
         "Find me a mentor", form("mentor", "Find me a mentor")),
    ]
    role_cards = "".join(f'<li><strong>{esc(t_)}</strong><span>{esc(d_)}</span><a class="btn btn-line" href="{esc(u_)}"{ext(u_)}>{esc(l_)}</a></li>'
                         for t_, d_, l_, u_ in ours_roles)
    op += f"""<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Our opportunities</h2></div>
  <ul class="ways aims roles">{role_cards}</ul>
</div></section>"""
    few = (f'<p class="small muted more-by-email">Only a few open right now. New ones go out by email first: '
           f'<a href="join.html#signup">join the mailing list</a>.</p>') if 0 < len(opps) < 5 else ""
    op += f"""<section class="section"><div class="wrap"><div class="sec-head"><h2>{TRAIL}PhDs, jobs and placements</h2></div><div class="list" data-more="3">{orows or '<p class="empty">Nothing open right now. New opportunities go out by email first: <a href="join.html#signup">join the mailing list</a>.</p>'}</div>{few}
  <div class="ask"><p><strong>Have an opportunity for nuclear PGRs and postdocs?</strong> Send us the details and a link.</p>{email_block()}</div></div></section>"""
    write("opportunities.html", layout("opportunities.html", "Opportunities", op, "PhDs, jobs, placements and bursaries for nuclear researchers.", "opportunities.html"))

    # ---- resources: documents that matter in the nuclear industry (content/resources.csv)
    rpath = CONTENT / "resources.csv"
    res = list(csv.DictReader(rpath.open(encoding="utf-8-sig"))) if rpath.exists() else []
    groups = list(dict.fromkeys(r["group"] for r in res))
    gkey = {g: re.sub(r"[^a-z]", "", g.lower())[:14] for g in groups}
    kinds = list(dict.fromkeys(r["kind"] for r in res))

    def res_item(r, cls="res"):
        yr = f'<span>{esc(r["year"])}</span>' if r.get("year") else ""
        return (f'<article class="{cls}" data-month="{gkey[r["group"]]}" data-tags="{esc(r["kind"].lower())}">'
                f'<p class="res-kind k-{esc(r["kind"].lower())}">{esc(r["kind"])}</p>'
                f'<h4><a href="{esc(r["url"])}"{ext(r["url"])}>{esc(r["title"])}</a></h4>'
                f'<p class="res-what">{esc(r["what"])}</p>'
                f'<p class="res-by"><span>{esc(r["publisher"])}</span>{yr}</p></article>')
    starters = [r for r in res if r.get("start")]
    start_html = "".join(
        f'<li><p class="res-kind k-{esc(r["kind"].lower())}">{esc(r["kind"])}</p>'
        f'<h3><a href="{esc(r["url"])}"{ext(r["url"])}>{esc(r["title"])}</a></h3>'
        f'<p>{esc(r["start"])}</p><p class="res-by"><span>{esc(r["publisher"])}</span></p></li>' for r in starters)
    topic_cards = []
    for g in groups:
        ask, intro = RES_GROUPS.get(g, (g, ""))
        items = [r for r in res if r["group"] == g]
        topic_cards.append(
            f'<details class="res-topic" id="{gkey[g]}" data-month-head="{gkey[g]}">'
            f'<summary><span class="res-head"><span class="res-group">{esc(g)}</span>'
            f'<span class="res-ask">{esc(ask)}</span>'
            f'{f"<span class=res-intro>{esc(intro)}</span>" if intro else ""}</span></summary>'
            f'<div class="res-items">{"".join(res_item(r) for r in items)}</div></details>')
    rs = page_head("Resources", "Recordings of our talks, and the laws, standards, strategies and data used across the nuclear industry.")
    recorded = talks()
    for v in recorded:
        talk_page(v)
    if recorded:
        rs += f"""
<section class="section" id="talks"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Talk recordings</h2></div>
  <p class="lead-in">Watch our past talks, with subtitles in English and other languages, adjustable speed and a transcript you can search.</p>
  <div class="talks">{"".join(talk_card(v) for v in recorded)}</div>
</div></section>"""
    jump = "".join(f'<a href="#{gkey[g]}">{esc(RES_GROUPS.get(g, (g, ""))[0])}</a>' for g in groups)
    rs += f"""
<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Start here</h2></div>
  <p class="lead-in">New to the field? These three cover most of what you'll need in your first year.</p>
  <ol class="res-start">{start_html}</ol>
</div></section>
<section class="section"><div class="wrap" data-filter-list>
  <div class="sec-head"><h2>{TRAIL}Find what you need</h2></div>
  <nav class="res-jump" aria-label="Questions">{jump}</nav>
  <div class="tools">{chips([(k.lower(), k) for k in kinds], "Type", "Every type")}
    <label class="search"><span class="small muted">Search</span><input type="search" data-search placeholder="Title or publisher"></label></div>
  <p class="count"><span data-shown>{len(res)}</span> resources</p>
  <div class="res-topics">{"".join(topic_cards)}</div>
  <p class="empty hidden" data-none>Nothing matches. Try another type or clear the search.</p>
  <div class="ask"><p><strong>Know a document every nuclear researcher should have?</strong> Send us the link.</p>{email_block()}</div>
</div></section>"""
    write("resources.html", layout("resources.html", "Resources", rs, "Key laws, standards, strategies and data for the nuclear industry, with links to the official sources.", "resources.html"))

    # ---- Daily Nucleus: a daily game (the page picks today's puzzle itself; see game.py)
    import game
    gdata = {"start": game.START, "url": CFG["base_url"].rstrip("/") + "/play", "names": game.NAMES, "symbols": game.SYMBOLS,
             "aliases": {k: v for k, v in game.ALIASES.items()}, **game.build()}
    gjson = json.dumps(gdata, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    gm = page_head("Daily Nucleus", "Five nuclear questions, one guess each. The rarer your answer, the more it "
                   "scores, and each question hides one rarest answer: the Isomer. A new set every day at midnight.") + f"""
<section class="section"><div class="wrap nk-wrap">
  <div class="nk" id="nucleus"{f' data-api="{members_api()}"' if accounts_on() else ''}><noscript><p>The game needs JavaScript switched on.</p></noscript></div>
  <script type="application/json" id="nucleus-data">{gjson}</script>
  <div class="nk-more">
    <details class="nk-how"><summary>How to play</summary><div class="prose">
      <p>Every question has at least 25 right answers, and you get one guess. Common answers score 1 point, uncommon
        ones 2 and rare ones 3. The Isomer, the single rarest answer, scores 5. A wrong answer scores 0, so it's
        a gamble: play safe, or go for something rarer.</p>
      <p>Type elements as a name or a symbol (<i>tin</i> or <i>Sn</i>), isotopes as <i>Sn-118</i>, <i>118Sn</i> or
        <i>tin-118</i> (or just the mass number when the question names the element), and everything else in words.
        Small spelling slips are forgiven, and if we can't read an element or isotope you can try again.</p>
      <p>Everyone plays the same set, and a new one opens at midnight in London. There are 50 sets, written for
        anyone in the nuclear world, from medicine and energy to project management, radiation protection and
        regulation: every set mixes nuclear, science, health and work questions. Missed a day? Play it from Past sets below (past sets don't count towards your stats). Your
        scores stay in this browser only.</p>
      <p class="small muted">Isotope data from the <a href="https://www-nds.iaea.org/relnsd/vcharthtml/VChartHTML.html"{ext("https://www-nds.iaea.org/")}>IAEA
        Live Chart of Nuclides</a>: "found in nature" means a measured natural abundance, and half-lives are
        for ground states. Think we've missed a right answer? <a href="mailto:{esc(CFG['email'])}?subject=Daily%20Nucleus">Tell us</a>.</p>
    </div></details>
    <details class="nk-how" hidden><summary>Yesterday's answers</summary><div id="nucleus-yesterday"></div></details>
    <details class="nk-how" hidden><summary>Past sets</summary><div id="nucleus-past"></div></details>
  </div>
</div></section>
<script src="assets/game.js?v={asset_v('game.js')}" defer></script>"""
    game_head = (f'<link rel="manifest" href="daily-nucleus.webmanifest">\n'
                 f'<link rel="apple-touch-icon" href="assets/icon-192.png?v={asset_v('icon-192.png')}">\n<meta name="theme-color" content="#121A4A">')
    write("play.html", layout("play.html", "Daily Nucleus", gm, "A daily set of five nuclear questions with one guess each: the rarer your answer, the more it scores.",
                              "play.html", head_extra=game_head,
                              image=("og-daily-nucleus.jpg", 1200, 627, "Daily Nucleus: five nuclear questions a day, one guess each. ciynn.com/play")))
    # the reminder's service worker: the server sends an empty push, and this shows the notification
    (OUT / "sw.js").write_text("""// Daily Nucleus reminders. The server sends an empty Web Push message (no content) to members who asked for a
// reminder and haven't played yet; this shows it, and a tap opens the game.
self.addEventListener('push', function (e) {
  e.waitUntil(self.registration.showNotification('Daily Nucleus', {
    body: 'Today\u2019s five questions are ready.', icon: 'assets/icon-192.png', badge: 'assets/icon-192.png', tag: 'daily-nucleus'
  }));
});
self.addEventListener('notificationclick', function (e) {
  e.notification.close();
  var url = new URL('play.html', self.registration.scope).href;
  e.waitUntil(clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (ws) {
    for (var i = 0; i < ws.length; i++) if (ws[i].url.indexOf('/play') >= 0 && 'focus' in ws[i]) return ws[i].focus();
    return clients.openWindow(url);
  }));
});
""", encoding="utf-8")
    # so the game can be added to a phone's home screen (iPhones only allow reminders from home-screen apps)
    (OUT / "daily-nucleus.webmanifest").write_text(json.dumps({
        "name": "Daily Nucleus", "short_name": "Nucleus", "start_url": "play.html", "scope": "./", "display": "standalone",
        "background_color": "#FFFFFF", "theme_color": "#121A4A",
        "icons": [{"src": "assets/icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "assets/icon-512.png", "sizes": "512x512", "type": "image/png"}]}, indent=1), encoding="utf-8")
    # a daily calendar reminder, for browsers that can't show notifications
    write_calendar_file("daily-nucleus.ics", [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CIYNN//website//EN", "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT", "UID:daily-nucleus@ciynn.github.io", f"DTSTAMP:{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}",
        f"DTSTART;TZID=Europe/London:{TODAY:%Y%m%d}T090000", f"DTEND;TZID=Europe/London:{TODAY:%Y%m%d}T091000",
        "RRULE:FREQ=DAILY", "SUMMARY:Daily Nucleus", "DESCRIPTION:Today's five nuclear questions are ready.",
        f"URL:{CFG['base_url']}play", "END:VEVENT", "END:VCALENDAR"])

    # ---- join
    ACCOUNT_ROUTE = f"""
<section class="section"><div class="wrap"><div class="route">
  <div><h2>Want more? Create a free account</h2>
    <p>Optional. Keep a profile, get suggestions that follow you between devices, see member exclusives
      such as talk recordings and slides, and choose whether to appear in the members' directory.</p></div>
  <div class="actions"><a class="btn btn-line" href="members.html#create">Create an account</a>
    <a class="btn btn-line" href="members.html">Sign in</a></div>
</div></div></section>"""
    jn = page_head("Join the network", "Free, and open to anyone at the University of Liverpool with an interest in nuclear science and technology, whatever their department.")
    jn += f"""
<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Who it's for</h2></div>
  <p class="about-lede join-who">Mainly PhD, MPhil and MRes students and postdocs, including the RAPTOR and SATURN-2 doctoral
    cohorts. Undergraduates and MSc students are welcome at most events, and some are open to early-career professionals in industry.</p>
</div></section>
<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}What you get</h2></div>
  <ul class="ways aims">
    <li><strong>Talks</strong><span>Industry and academic speakers on fission, fusion, decommissioning, radiation protection,
      nuclear medicine, policy and careers.</span></li>
    <li><strong>Workshops</strong><span>Practical sessions, from detectors to Monte Carlo modelling and routes to chartership.</span></li>
    <li><strong>Site visits</strong><span>Visits and industry evenings with employers in the North West.</span></li>
    <li><strong>An audience</strong><span>A place to try out your research on people from other departments.</span></li>
    <li><strong>News by email</strong><span>Our summer school, events digest and opportunities.</span></li>
    <li><strong>Free</strong><span>No fees, and you can leave at any time.</span></li>
  </ul>
  <div class="actions join-jump"><a class="btn btn-gold" href="#signup">Join the mailing list</a></div>
</div></section>
{ACCOUNT_ROUTE if accounts_on() else ""}
<section class="form-band" id="signup"><div class="wrap">
  <div class="form-intro"><h2>{TRAIL}Join the mailing list</h2><p>It takes under a minute. We use your details only to tell you about the
    network's events and opportunities; they stay with the committee and are never shared with partners. You can leave
    at any time. See our <a href="privacy.html">privacy notice</a>.</p></div>
  {mail_form("join", "Join the network", "Full name", JOIN_FIELDS, "Sign up by email",
             "The button opens your email app with this message ready. Press send there to join.",
             api_send="Sign up", thanks="You're on the list. Our next email will tell you what's coming up.")}
</div></section>
<section class="section"><div class="wrap"><div class="ask"><p><strong>Questions first?</strong> Ask us anything.</p>{email_block()}</div></div></section>"""
    write("join.html", layout("join.html", "Join the network", jn, "Join the Chadwick Institute Young Nuclear Network: free for nuclear researchers at Liverpool.", "join.html"))

    # ---- partners: flexible, one-off help is as welcome as anything longer
    ways = [
        ("Give a talk", "One talk, once. Your work, your career, or where your field is going; 30 to 60 minutes, in person or online."),
        ("Run a workshop or careers session", "A hands-on session, a CV clinic, or an honest look at what working in your organisation is like."),
        ("Host a visit", "Show a small group around your site, lab or office. We'll handle names for security checks well ahead."),
        ("Share an opportunity", "Placements, internships, jobs, PhDs or events. Send them over and we'll pass them on."),
        ("Mentor someone", "An occasional conversation with a PhD student or postdoc thinking about their next step."),
        ("Support an event", "Refreshments, a prize for a student talk, or help with a student's travel. Small things make a big difference."),
        ("Help with the summer school", "Teach a session, lend kit, or support a place for a student who couldn't otherwise come."),
    ]
    way_list = "".join(f"<li><strong>{esc(t)}</strong><span>{esc(d)}</span></li>" for t, d in ways)
    pt = page_head("Work with us", "Whether you can give a talk or would like to do more over time, we'd love to hear from you. "
                   "There's no fee, no minimum and no yearly commitment: just whatever suits you.", tabs_for="partners.html")
    pt += f"""
<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Ways to help</h2></div>
  <p class="lead-in">Do as much or as little as you like. Most people start with a single talk, and that alone means a lot to
    our members.</p>
  <ul class="ways">{way_list}</ul>
</div></section>
<section class="section"><div class="wrap cols">
  <div><h2>{TRAIL}How it works</h2><ol class="steps">
    <li><span>Tell us what you have in mind, using the form below or by email. A rough idea is plenty.</span></li>
    <li><span>We'll get back to you within a week to find a date and format that suit you.</span></li>
    <li><span>We look after the room, the audience and the publicity. You just turn up, or join online.</span></li>
    <li><span>Afterwards we'll let you know how it went, and say thank you properly.</span></li></ol>
    <p class="small muted">If you'd like to give money or equipment, it goes through the Chadwick Institute at the University of
      Liverpool so it is handled properly, and we'll agree in a short note what it's for.</p></div>
  <div><h2>{TRAIL}What we'll do in return</h2><ul class="checks">
    <li><strong>Thanks.</strong> We'll thank you publicly, on this website and LinkedIn, if you'd like us to.</li>
    <li><strong>Introductions.</strong> We'll introduce you to members working in your area.</li>
    <li><strong>Reach.</strong> We'll share your opportunities with people who are looking for them.</li>
    <li><strong>Privacy.</strong> Members' personal details stay private: we never pass them on.</li>
    <li><strong>Independence.</strong> Support never buys influence over research, teaching or what the network says, and
      we're open about who helps us.</li></ul></div>
</div></section>
<section class="form-band" id="register"><div class="wrap">
  <div class="form-intro"><h2>{TRAIL}Get in touch</h2><p>Tell us a little about yourself and what you'd like to do. Tick as many
    or as few as you like; we'll reply within a week.</p></div>
  {mail_form("partner", "Getting involved", "Organisation", PARTNER_FIELDS, "Write the email", api_send="Send")}
</div></section>"""
    write("partners.html", layout("partners.html", "Work with us", pt, "Give a one-off talk, host a visit or help in another way: work with the Chadwick Institute Young Nuclear Network.", "partners.html"))

    # ---- about
    aims = [("Community", "A cross-disciplinary community of nuclear researchers at Liverpool."),
            ("Industry", "Lasting relationships with employers, starting with the North West nuclear cluster."),
            ("Professional development", "Support towards membership of professional bodies, CPD and, in time, chartership."),
            ("Skills", "Practical, employer-relevant training, starting with an annual summer school."),
            ("Visibility", "A higher profile for Liverpool's nuclear research, regionally and nationally."),
            ("Outreach", "Public engagement and schools outreach on nuclear science and radiation.")]
    partners = [("Nuclear Institute", "https://www.nuclearinst.com/"),
                ("Nuclear Institute Young Generation Network", "https://www.nuclearinst.com/about/ygn/"),
                ("Society for Radiological Protection", "https://srp-uk.org/"),
                ("British Nuclear Medicine Society", "https://www.bnms.org.uk/"),
                ("Institute of Physics and Engineering in Medicine (IPEM)", "https://www.ipem.ac.uk/"),
                ("UK Fusion Student Network", "https://www.ukfsn.co.uk/"),
                ("Employers across the North West nuclear cluster", "https://nwna.co.uk/")]
    aim_list = "".join(f"<li><strong>{esc(t_)}</strong><span>{esc(d_)}</span></li>" for t_, d_ in aims)
    partner_list = "".join(f'<li><a href="{esc(u)}"{ext(u)}>{esc(n)}</a></li>' if u else f"<li>{esc(n)}</li>" for n, u in partners)
    ab = page_head("About the network", f"{esc(CFG['tagline'])}", tabs_for="about.html")
    ab += f"""
<section class="section"><div class="wrap about-intro">
  <p class="about-lede">Nuclear researchers at Liverpool sit across Physics, Engineering, Chemistry, Environmental Sciences,
    Medicine and beyond, yet rarely meet. We bring them together: a student-led community of PGRs and postdocs, hosted by
    the Chadwick Institute for Nuclear Innovation. The student committee runs the network and makes its decisions, and
    Prof Peter Bryant, Director of the Chadwick Institute, is our academic adviser.</p>
  <aside class="about-aside"><figure class="chadwick"><img src="images/about/james_chadwick.jpg" width="800" height="600"
      alt="Sir James Chadwick in a tweed suit, round glasses and a patterned tie, looking down to his left, around 1945" loading="lazy" decoding="async">
      <figcaption>{photo_credit("about/james_chadwick.jpg")}</figcaption></figure>
    <div class="chadwick-text"><p class="who"><strong>Sir James Chadwick</strong> <span>1891–1974 · Nobel Prize in Physics, 1935</span></p>
    <p>The Institute, launched in June 2026, is named after him. He discovered the neutron and held the Chair of Physics at Liverpool.</p>
    <p><a href="chadwick.html">Chadwick in Liverpool</a></p></div></aside>
</div></section>

<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}What we aim to do</h2></div>
  <ul class="ways aims">{aim_list}</ul>
</div></section>
{committee_section()}
<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Who we work with</h2></div>
  <ul class="partner-list">{partner_list}</ul>
</div></section>

<section class="band contact-band"><div class="wrap">
  <div><h2>{TRAIL}Get in touch</h2>
    <p>Questions, ideas, or want to help run something? Email us, or message us on LinkedIn, WhatsApp or Instagram
      (their logos are at the top of every page).</p></div>
  <div class="contact-side">{email_block()}
    <div class="actions"><a class="btn btn-line" href="{CFG['linktree']}"{ext(CFG['linktree'])}>Instagram and more</a>
      <a class="btn btn-line" href="partners.html">Work with us</a></div></div>
</div></section>"""
    write("about.html", layout("about.html", "About", ab, "About the Chadwick Institute Young Nuclear Network: who we are, what we do and who we work with.", "about.html"))

    # ---- Chadwick in Liverpool: his years here, what survives, and where to read more (every fact from a linked source)
    src = {
        "wiki": ("Wikipedia, James Chadwick", "https://en.wikipedia.org/wiki/James_Chadwick"),
        "holt": ("J. R. Holt, James Chadwick at Liverpool (1994)", "https://doi.org/10.1098/rsnr.1994.0030"),
        "pw": ("Physics World (2022)", "https://physicsworld.com/a/the-legacy-of-liverpools-forgotten-synchrocyclotron/"),
        "rowlands": ("P. Rowlands, The Liverpool 156-inch synchrocyclotron (2023)",
                     "https://indico.global/event/5641/contributions/45242/attachments/22196/37318/Daresbury2023.pdf"),
        "nml": ("National Museums Liverpool", "https://liverpoolmuseums.org.uk/artifact/cyclotron-dees"),
        "foot": ("Liverpool Footprints", "https://www.liverpoolfootprint.co.uk/chadwick-james"),
        "pt": ("Physics Today (1996)", "https://physicstoday.aip.org/features/liverpool-and-berkeley-the-chadwick-lawrence-letters"),
    }
    def cite(*keys):
        return " ".join(f'<a class="cite" href="{src[k][1]}"{ext(src[k][1])}>{esc(src[k][0].split(",")[0].split(" (")[0])}</a>' for k in keys)
    timeline = [
        ("1935", "Offered the Lyon Jones Chair of Physics in March, in his wife's home town, and took it up on 1 October. "
                 "The laboratory was so old it still ran on direct current. In November his Nobel Prize for discovering the "
                 "neutron was announced.", ("wiki",)),
        ("1935–39", "Built a 37-inch cyclotron in the basement of the George Holt Building. Bernard Kinsey and Harold Walke "
                    "came from Ernest Lawrence's group at Berkeley to help; Metropolitan-Vickers made the 50-ton magnet and "
                    "vacuum chamber at Trafford Park; a local firm gave the copper for the coils. The University and the Royal "
                    "Society gave £2,000 each. The machine cost £5,184, and Chadwick paid the rest from his Nobel Prize money.",
                    ("wiki", "rowlands")),
        ("1936", "Mike Moore came from Metropolitan-Vickers to fit the cyclotron's magnet and stayed: Chadwick hired him, and he "
                 "ran much of the technical work for years.", ("rowlands",)),
        ("1938", "Joined Lord Derby's commission on cancer treatment in Liverpool. He hoped neutrons and radioactive isotopes "
                 "from the cyclotron would help fight cancer.", ("wiki",)),
        ("1939", "The cyclotron was running by July. When war came, much of its work turned to measuring how uranium and "
                 "plutonium capture neutrons.", ("wiki", "rowlands")),
        ("1940–41", "On the MAUD Committee, Chadwick's Liverpool team measured the cross sections of uranium-235 while bombing "
                    "blew the lab's windows out so often they were replaced with cardboard. In July 1941 he wrote the final "
                    "draft of the MAUD Report, which in October reached President Roosevelt and spurred the US bomb project.",
                    ("wiki",)),
        ("1943–46", "Left Joseph Rotblat in charge in Liverpool and led the British Mission to the Manhattan Project, living at "
                    "Los Alamos from early 1944 under the cover name James Chaffee.", ("wiki",)),
        ("1946–47", "The Liverpool group's wartime work won funding for a 156-inch synchrocyclotron for 400 MeV protons. "
                    "Chadwick and his team drew up the plans in 1947.", ("pw",)),
        ("1948", "Left to become Master of Gonville and Caius College, Cambridge, just as building began.", ("wiki", "pw")),
        ("1949–68", "Herbert Skinner came from Harwell to lead the department and the build. The magnet arrived on Mount "
                    "Pleasant in 1951, the Nuclear Physics Research Laboratory was finished in 1952, and the first beam came in "
                    "April 1954. The machine ran until 1968. Rotblat said the idea of building it into the mound by the Catholic "
                    "cathedral's crypt came to him after visiting the catacombs in Rome.", ("rowlands", "pw")),
    ]
    tl = "".join(f'<li><span class="tl-when">{esc(w)}</span><p>{esc(t)} <span class="cites">{cite(*k)}</span></p></li>'
                 for w, t, k in timeline)
    relics = [
        ("Cyclotron dees", "National Museums Liverpool, object 1980.833",
         "The two D-shaped electrodes from the cyclotron Chadwick built at the University.", "nml"),
        ("The 156-inch machine's rotating condenser", "World Museum Liverpool collection",
         "The part that swept the radio frequency as protons sped up, with its frame. The museum acquired it in 1975; it was "
         "shown at the Victoria Gallery & Museum from 2014 and has been in storage since at least 2018.", "pw"),
        ("Chadwick's papers", "Churchill Archives Centre, Cambridge",
         "His letters and papers, open to the public.", "https://archivesearch.lib.cam.ac.uk/repositories/9/resources/1474"),
        ("Department of Physics records", "University of Liverpool Special Collections & Archives",
         "Chadwick's correspondence and other papers, and the minutes of the 156-inch Cyclotron Progress Committee.",
         "https://sca-archives.liverpool.ac.uk/Record/108890"),
        ("Letters with Ernest Lawrence", "Bancroft Library, University of California, Berkeley",
         "26 letters, 1935–47, between the discoverer of the neutron and the inventor of the cyclotron.", "pt"),
        ("His Nobel medal", "Private collection",
         "Sold at auction in 2014 for $329,000.", "wiki"),
    ]
    def link_of(k):
        return src[k][1] if k in src else k
    rl = "".join(f'<li><h3><a href="{link_of(k)}"{ext(link_of(k))}>{esc(n)}</a></h3><p class="where">{esc(w)}</p><p>{esc(d)}</p></li>'
                 for n, w, d, k in relics)
    named = [("The Chadwick Laboratory", "the University of Liverpool's physics building", "wiki"),
             ("The Sir James Chadwick Chair of Experimental Physics", "named in 1991, the centenary of his birth", "wiki"),
             ("The Chadwick Institute for Nuclear Innovation", "launched at Liverpool in June 2026; our host", ""),
             ("Otterspool Bank, Aigburth Vale", "the house he lived in for his 13 years in Liverpool, since demolished", "foot"),
             ("Chadwick crater", "on the Moon", "wiki")]
    nl = "".join(f"<li><strong>{esc(n)}</strong> <span>{esc(d)}</span>{' ' + cite(k) if k else ''}</li>" for n, d, k in named)
    reading = [
        ("J. R. Holt, “James Chadwick at Liverpool”, Notes and Records of the Royal Society 48 (1994) 299–308",
         "https://doi.org/10.1098/rsnr.1994.0030", "By one of his students. Free to read."),
        ("R. Lea, “The legacy of Liverpool's forgotten synchrocyclotron”, Physics World (2022)",
         src["pw"][1], "What happened to the 156-inch machine. Free with registration."),
        ("P. Rowlands, “The Liverpool 156-inch synchrocyclotron”, talk slides (2023)", src["rowlands"][1],
         "Photos of the building, the magnet's delivery and the machine."),
        ("A. Brown, “Liverpool and Berkeley: The Chadwick–Lawrence Letters”, Physics Today 49 (1996)", src["pt"][1], ""),
        ("A. Brown, The Neutron and the Bomb: A Biography of Sir James Chadwick (Oxford University Press, 1997)", "",
         "The full biography."),
        ("C. Welsch, “Happy Birthday Sir James Chadwick”, University of Liverpool news (2016)",
         "https://news.liverpool.ac.uk/2016/10/20/happy-birthday-sir-james-chadwick/", ""),
        ("“Chadwick, Liverpool and the Bomb”, University of Liverpool repository",
         "https://livrepository.liverpool.ac.uk/3175960/1/266221.pdf", ""),
        ("James Chadwick, Wikipedia", src["wiki"][1], "Well sourced, with a long list of references."),
    ]
    rd = "".join((f'<li><a href="{u}"{ext(u)}>{esc(t)}</a>' if u else f"<li>{esc(t)}") + (f" <span>{esc(n)}</span>" if n else "") + "</li>"
                 for t, u, n in reading)
    ch = page_head("Chadwick in Liverpool", "James Chadwick held Liverpool's Chair of Physics from 1935 to 1948. He built a "
                   "cyclotron here, led Britain's part in the atomic bomb from here, and planned the machine that came after him.",
                   tabs_for="about.html")
    ch += f"""
<section class="section"><div class="wrap chad-intro">
  <figure class="chad-portrait"><img src="images/about/james_chadwick.jpg" width="800" height="600"
      alt="Sir James Chadwick in a tweed suit, round glasses and a patterned tie, around 1945" loading="lazy" decoding="async">
    <figcaption>{photo_credit("about/james_chadwick.jpg")}</figcaption></figure>
  <div class="prose">
    <p>Chadwick discovered the neutron at Cambridge in 1932. Three years later he left for Liverpool, partly because he couldn't
      persuade Rutherford to build a cyclotron, and Liverpool promised him the money to build his own.
      <span class="cites">{cite("rowlands")}</span></p>
    <p>He turned an out-of-date laboratory into one of Britain's centres of nuclear physics. Sir James Mountford, the
      University's Vice-Chancellor, wrote after the war that he had never seen a man "so physically, mentally and spiritually
      tired". <span class="cites">{cite("wiki")}</span></p>
  </div>
</div></section>

<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}His years here</h2></div>
  <ol class="timeline">{tl}</ol>
</div></section>

<section class="section"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}What survives</h2>
    <p>Objects and papers from Chadwick's Liverpool years, and where they are now. Check with the museum or archive before
      you visit: not everything is on show.</p></div>
  <ul class="relics">{rl}</ul>
</div></section>

<section class="section"><div class="wrap cols">
  <div><div class="sec-head"><h2>{TRAIL}Named after him</h2></div>
    <ul class="named">{nl}</ul></div>
  <div><div class="sec-head"><h2>{TRAIL}Read more</h2></div>
    <ul class="reading">{rd}</ul></div>
</div></section>

<section class="band contact-band"><div class="wrap">
  <div><h2>{TRAIL}Know more?</h2>
    <p>If you have photos, objects, documents or stories from Liverpool physics in Chadwick's time, we'd like to add them to
      this page. Email us.</p></div>
  <div class="contact-side">{email_block()}</div>
</div></section>"""
    write("chadwick.html", layout("chadwick.html", "Chadwick in Liverpool", ch,
                                  "James Chadwick's years at the University of Liverpool, 1935 to 1948: the cyclotrons, the war, "
                                  "what survives and where to read more.", "chadwick.html"))

    # ---- research: members' papers and reports. Locked (no entries or files published) until research_open is true
    research = sorted(load("research"), key=lambda r: r.get("date", ""), reverse=True)
    is_open = bool(CFG.get("research_open"))
    share = f"""
<section class="form-band" id="share"><div class="wrap">
  <div class="form-intro"><h2>{TRAIL}Share your paper</h2><p>Members can share a paper, preprint, report or thesis chapter. Send us
    the details and a link (a DOI or arXiv link is best); if it isn't published anywhere, we'll ask you for the file.
    The committee checks each one before it goes up.</p></div>
  {mail_form("paper", "Paper for the research page", "Title", PAPER_FIELDS, "Write the email",
             "If you're sending a file, attach it in your email app before you send.",
             api_send="Send", api_note="Sending a file? We'll reply by email so you can attach it.")}
</div></section>"""
    if is_open:
        rows = []
        for r in research:
            f = r.get("file", "")
            src = (HERE / f).resolve() if f and not f.startswith("http") else None
            if src and src.exists():
                (OUT / "research").mkdir(exist_ok=True)
                shutil.copy2(src, OUT / "research" / src.name)
                link = f"research/{src.name}"
            else:
                link = r.get("link") or f
            rows.append(f'''<article class="paper"><span class="tag">{esc(r.get("kind", "Paper"))}</span>
  <h3><a href="{esc(link)}"{ext(link)}>{esc(r["title"])}</a></h3>
  <p class="byline">{esc(r.get("authors", ""))}{", " + fmt(date_of(r["date"]), False) if date_of(r.get("date")) else ""}</p>
  <p class="muted">{inline(r.get("summary", ""))}</p>
  <details><summary>Abstract</summary><div class="prose">{markdown(r["body"])}</div></details></article>''')
        rs = page_head("Research", "Papers, reports and projects by members of the network.")
        rs += f'<section class="section"><div class="wrap"><div class="papers">{"".join(rows) or "<p class=empty>Nothing here yet.</p>"}</div></div></section>{share}'
    else:
        rs = page_head("Research", "Papers, reports and projects by members of the network.")
        rs += f"""<section class="section"><div class="wrap"><div class="locked">
  <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M7 10V7a5 5 0 0 1 10 0v3h1a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1h1Zm2 0h6V7a3 3 0 0 0-6 0v3Z"/></svg>
  <div><h2>Opening soon</h2><p>We're getting this section ready. When it opens it will hold papers, reports and project
    write-ups by our members, starting with the network's own research on the Chadwick Institute and the North West
    nuclear sector. Join the network to hear when it opens.</p>
  <div class="actions"><a class="btn btn-gold" href="join.html">Join the network</a></div></div>
</div></div></section>"""
    write("research.html", layout("research.html", "Research", rs, "Papers, reports and projects by members of the Chadwick Institute Young Nuclear Network.", "research.html"))

    # ---- members' area (accounts on the p520 form server, forms_server/members.py). Without forms_api it says it opens soon.
    write("members.html", members_page())

    # ---- privacy and 404
    pv = page_head("Privacy", "What the network keeps about you, why, and how to see, change or delete it.")
    pv += f"""<section class="section"><div class="wrap"><div class="prose doc">
  <h2>Who we are</h2>
  <p>This website belongs to the Chadwick Institute Young Nuclear Network, a student-led network hosted by the
    {esc(CFG['host'])} at the University of Liverpool. The network's student committee decides what personal data is
    kept and why, and answers any question about it. Contact us at the address below.</p>{email_block()}
  <h2>This website</h2>
  <p>This website uses no cookies, analytics or tracking. Its pages, fonts and pictures all come from this website, so
    your browser doesn't contact anyone else when you read it, except where you follow a link. It is hosted on GitHub
    Pages, which keeps standard server logs (such as IP addresses) for security; see
    <a href="https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement"{ext("https://docs.github.com")}>GitHub's privacy statement</a>.</p>
  <h2>Suggestions "for you"</h2>
  <p>If you choose interests on the <a href="for-you.html">For you</a> page, they are saved in your own browser (its local
    storage), on that device only, so the site can show suggestions. If you also tick "learn from what I open", the
    browser counts which subjects you open, again only on your device. None of it is sent to us or anyone else, and
    "Forget me" deletes it. If you never use the page, nothing is stored.</p>
  <h2>The daily game</h2>
  <p>Daily Nucleus keeps your progress and scores in your own browser's storage, on your device; clearing your
    browser's site data removes them. If you play without signing in, nothing about your games is sent to us.</p>
  <p>If you're signed in to a member account, your score for each day is also saved on the network's server, so you
    keep it on every device. Friends you have accepted see your username, name and daily scores; someone you send a
    friend request to sees your username and name. Nobody else sees your scores. Once at least five members have played
    a day's set, the game uses how many people got each score that day to show where you rank; only those counts are
    shared, never names.</p>
  <p>If you turn on reminders, your browser gives us an address to send notifications to, which we keep encrypted, and
    we keep the hour you chose. Each day you haven't played, we send an empty message to that address through your
    browser maker's push service (Google, Apple, Mozilla or Microsoft), and your browser shows the reminder. Turn
    reminders off in the game, or block notifications for this site, and they stop. Deleting your account deletes your
    scores, friends and reminders.</p>
  <h2 id="members">Member accounts</h2>
  <p>If you create a free account, your account and profile are kept on the network's own server, a computer run by
    the student committee in Liverpool, reached over an encrypted (HTTPS) connection. Everything in your account is
    stored encrypted. Your password is kept only as a secure, one-way (salted, hashed) version; nobody,
    including the committee, can see it. Your browser keeps a sign-in token, not your password, until you sign out.
    Your name, username and email are needed to run your account; everything else in your profile is optional, and
    each field says what it's used for. Dietary and access needs are kept only if you tick the box that allows it.
    Other members see you in the directory only if you choose to be listed, and then only the details listed there.
    The committee can see member profiles in order to run the network, and never shares them with partners or anyone
    else. You can download your data or delete your account at any time from the Account tab; deleting it removes your
    profile straight away. Accounts unused for three years are deleted.</p>
  <h2>Signing up and other forms</h2>
  <p>When you send one of the forms on this website, your answers go to a small form server run by the student
    committee on a computer in Liverpool, and are kept there in a private database. Only the committee can
    read them. The server doesn't keep your IP address: it holds a scrambled, one-way version in memory for an hour,
    only to block floods of spam. If the server can't be reached, the form opens your own email app instead, and
    nothing reaches us until you press send. We ask only for what we need: your name, email, department and interests
    (or, if you'd like to work with us, your organisation and contact details), plus anything a particular form asks
    for, such as an entry for a competition. Your details are used only for the reason the form gives and never shared
    with partners or anyone else.</p>
  <h2>Why we're allowed to use your data</h2>
  <ul>
    <li><strong>Our emails</strong>: because you asked for them (consent). Every email has an unsubscribe link.</li>
    <li><strong>Your account, event places and sign-ups</strong>: because you asked us to provide them.</li>
    <li><strong>Dietary and access needs</strong>: only with your explicit consent, given by ticking the box.</li>
    <li><strong>Blocking spam on the forms</strong>: our legitimate interest in keeping the forms working.</li>
  </ul>
  <h2>Who else handles it</h2>
  <p>We don't sell or share your details. A few services carry them for us:</p>
  <ul>
    <li><strong>GitHub</strong> hosts this website (see above).</li>
    <li><strong>Microsoft Outlook</strong> holds our email account, so your emails to us and our emails to you pass through it.</li>
    <li><strong>Tailscale</strong> carries the encrypted connection to our form server. It sees your IP address but
      can't read what you send.</li>
  </ul>
  <p>GitHub and Microsoft are based in the United States, and Tailscale in Canada, so your data may be handled outside
    the UK.</p>
  <h2>How long we keep it</h2>
  <ul>
    <li>The mailing list: until you unsubscribe.</li>
    <li>Sign-ups and entries for a single event: deleted after the event.</li>
    <li>Accounts: until you delete yours, or three years after you last signed in.</li>
  </ul>
  <h2>Your rights</h2>
  <p>You can ask to see, correct or delete what we hold about you, ask us to stop using it, or take back your consent
    at any time. Email us; the law gives us a month to reply. If you're unhappy with how we've handled your data, you can
    complain to the Information Commissioner's Office at <a href="https://ico.org.uk/make-a-complaint/"{ext("https://ico.org.uk")}>ico.org.uk</a>.</p>
  <h2>Other organisations' events and news</h2>
  <p>Event and conference listings are collected from other organisations' public pages, and the News page shows
    headlines from news sites' public feeds. We keep only the title or headline, dates, place, organiser or source,
    and a link; their descriptions and pictures stay on their sites. The pictures on the News page are our own
    licensed photos, chosen by topic; see <a href="accessibility.html#credits">credits</a>.</p>
</div></div></section>"""
    pv = re.sub(r"<h2([^>]*)>", lambda m: f"<h2{m.group(1)}>{TRAIL}", pv.replace('class="prose doc"', 'class="prose doc legal"'))
    write("privacy.html", layout("privacy.html", "Privacy", pv, "How the Chadwick Institute Young Nuclear Network handles personal data."))
    credit_rows = "".join(f"<li>{photo_credit(f)}</li>" for f in PHOTO_CREDITS)
    ac = page_head("Accessibility and credits", "How we try to make this website work for everyone, and who made the pictures, fonts and data it uses.")
    ac += f"""<section class="section"><div class="wrap"><div class="prose doc">
  <h2>Accessibility</h2>
  <p>We want everyone to be able to use this website. It is built to work with a keyboard, screen readers and zoom up to
    400%, to follow your device's settings for reduced motion, and to keep text readable against its background. We aim
    to meet the Web Content Accessibility Guidelines (WCAG) 2.2 at level AA.</p>
  <p>Some things may fall short. The talk recordings have captions, which were made automatically and may contain mistakes.
    Documents and other organisations' websites we link to may not be fully accessible.</p>
  <p>If something doesn't work for you, or you need information in a different format, please email us.</p>{email_block()}
  <p>This statement was last reviewed on {fmt(TODAY, False)}.</p>
  <h2 id="credits">Photos</h2>
  <ul>{credit_rows}</ul>
  <p>Some photos are cropped or resized to fit the page. Logos and pictures of partner organisations and their events
    belong to those organisations.</p>
  <h2>Fonts, maps and data</h2>
  <ul>
    <li>IBM Plex Sans and IBM Plex Sans Condensed, by IBM, used under the
      <a href="assets/fonts/OFL.txt">SIL Open Font License 1.1</a>.</li>
    <li>Conference map: Natural Earth (public domain); places from GeoNames via Open-Meteo (CC BY 4.0); facilities
      from Wikidata (CC0).</li>
    <li>Daily Nucleus: nuclide data from the IAEA's Live Chart of Nuclides. The questions and answer lists are our own.</li>
  </ul>
  <h2>Other organisations' listings and links</h2>
  <p>Events, conferences, opportunities and news from other organisations belong to them. We copy only the basic facts and
    link to their pages; check the organiser's page before you book or apply. We aren't responsible for the content of
    other websites.</p>
</div></div></section>"""
    ac = re.sub(r"<h2([^>]*)>", lambda m: f"<h2{m.group(1)}>{TRAIL}", ac.replace('class="prose doc"', 'class="prose doc legal"'))
    write("accessibility.html", layout("accessibility.html", "Accessibility and credits", ac,
                                       "Accessibility statement and credits for the Chadwick Institute Young Nuclear Network website."))
    nf = page_head("Page not found", 'That page has moved or never existed. Try the <a href="index.html">home page</a> or our <a href="events.html">events</a>.')
    write("404.html", layout("404.html", "Page not found", nf, "Page not found."))

    # ---- items.json: what the "For you" suggestions choose from (read only by the visitor's own browser)
    items = []
    for e in own_up:
        d = date_of(e.get("date")) or date_of(e.get("deadline"))
        items.append({"kind": "ours", "title": e["title"], "url": f"events.html#{e.get('id') or e['slug']}",
                      "start": d.isoformat() if d else "", "org": "Us", "region": "uk",
                      "fields": interests_of(e["title"] + " " + e["body"][:400]) + ["ours"]})
    for e in events:
        items.append({"kind": "event", "title": e["title"], "url": e["url"], "start": e["start"], "end": e["end"], "org": e["org"],
                      "region": region_of("", e.get("location", "") + " " + e.get("category", "")),
                      "fields": interests_of(e["title"] + " " + e.get("category", ""), e["org"])})
    for c in confs:
        g = geo.get(c.get("location", "")) if c.get("location") else None
        items.append({"kind": "conference", "title": c["title"], "url": c["url"], "start": c["start"], "end": c.get("end") or c["start"], "org": c["org"],
                      "place": g[2] if g else c.get("location", ""),
                      "region": region_of(g[2].split(", ")[-1] if g else "", c.get("location", "")) if (g or c.get("location")) else "world",
                      "fields": sorted(set([FIELD_KEYS.get(c["field"], "")] + interests_of(c["title"], c["org"])) - {""})})
    for o in opps:
        items.append({"kind": "opportunity", "title": o["title"], "url": "opportunities.html", "start": o.get("closes", ""),
                      "org": o.get("organisation", ""), "region": "uk",
                      "fields": sorted(set(interests_of(o["title"] + " " + o["body"]) + ["careers"]))})
    for n in news[:12]:
        items.append({"kind": "news", "title": n["title"], "url": f"news/{n['slug']}.html", "start": n.get("date", ""),
                      "org": "News", "region": "uk", "fields": interests_of(n["title"] + " " + n.get("summary", "") + " " + n["body"][:600])})
    for s in found_news or []:                   # nuclear news from other sites
        items.append({"kind": "news", "title": s["title"], "url": s["url"], "start": s["date"], "org": s["source"],
                      "region": s["region"], "fields": interests_of(s["title"])})
    seen, unique = set(), []                     # an IOP conference is both an event and a conference: keep one
    for it in sorted(items, key=lambda i: i["kind"] != "conference"):
        k = (re.sub(r"\W", "", it["title"].lower()), it["start"])
        if k not in seen:
            seen.add(k)
            unique.append(it)
    items = [dict(it, url=short(it["url"])) if it.get("url") and not re.match(r"[a-z]+:", it["url"]) else it for it in unique]
    (OUT / "items.json").write_text(json.dumps({"built": TODAY.isoformat(), "fields": {FIELD_KEYS[f]: f for f, _ in FIELDS} | {"careers": "Careers and skills"},
                                                "items": items}, ensure_ascii=False), encoding="utf-8")

    # ---- For you: the visitor tells us (or lets the site learn) what they're into; all of it stays in their browser
    field_boxes = "".join(f'<label><input type="checkbox" name="interest" value="{FIELD_KEYS[f]}"> {esc(f)}</label>' for f, _ in FIELDS)
    field_boxes += '<label><input type="checkbox" name="interest" value="careers"> Careers and skills</label>'
    fy = page_head("For you", "Tell us what you're into and we'll pick the events, conferences and opportunities most likely to suit you. "
                   "Your choices are kept only in this browser, on this device: we never see them.")
    fy += f"""
<section class="section"><div class="wrap foryou" data-foryou-page>
  <form class="mailform prefs" data-prefs>
    <fieldset class="field"><legend>I'm interested in</legend><div class="boxes">{field_boxes}</div></fieldset>
    <div class="grid">
      <label class="field"><span>I am</span><select name="role"><option value="">Rather not say</option>
        <option value="undergrad">An undergraduate or MSc student</option><option value="pgr">A PhD student</option>
        <option value="postdoc">A postdoc or researcher</option><option value="industry">Working in industry</option>
        <option value="staff">University staff</option></select></label>
      <label class="field"><span>I'd travel to</span><select name="travel"><option value="anywhere">Anywhere</option>
        <option value="europe">The UK and Europe</option><option value="uk">The UK only</option><option value="online">Online only</option></select></label>
    </div>
    <label class="agree wide"><input type="checkbox" name="learn"> <span>Learn from what I open: a small model in this
      browser notices which events I pick and suggests ones like them (it never leaves this device)</span></label>
    <div class="actions"><button class="btn btn-navy" type="submit">Save and show my suggestions</button>
      <button class="btn btn-line" type="button" data-forget>Forget me</button></div>
    <p class="small muted hidden" role="status" data-saved>Saved in this browser.</p>
  </form>
  <div class="results"><div class="sec-head"><h2>{TRAIL}Suggested for you</h2></div>
  <div class="list" data-suggestions data-limit="20"><p class="note">Choose a few interests above and we'll suggest things here.</p></div>
  <p class="learned" data-learned></p>
  <p class="small muted">Nothing is sent anywhere. "Forget me" deletes it all.</p></div>
</div></section>"""
    write("for-you.html", layout("for-you.html", "For you", fy, "Suggestions picked for your interests, kept only in your browser.", "for-you.html"))

    # ---- feeds and data
    items = "".join(
        f"<item><title>{esc(n['title'])}</title><link>{CFG['base_url']}news/{n['slug']}</link>"
        f"<guid>{CFG['base_url']}news/{n['slug']}.html</guid><description>{esc(n.get('summary', ''))}</description>"
        f"<pubDate>{dt.datetime.combine(date_of(n['date']) or TODAY, dt.time(9)).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate></item>"
        for n in news[:20])
    (OUT / "feed.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{esc(CFG["name"])}: news</title>'
        f'<link>{CFG["base_url"]}</link><description>{esc(CFG["tagline"])}</description>{items}</channel></rss>', encoding="utf-8")
    pages = [p.relative_to(OUT).as_posix() for p in OUT.rglob("*.html") if p.name != "404.html"]
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
        "".join(f"<url><loc>{CFG['base_url']}{'' if p == 'index.html' else short(p)}</loc></url>" for p in sorted(pages)) +
        "</urlset>", encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {CFG['base_url']}sitemap.xml\n", encoding="utf-8")

    print(f"Built {len(pages) + 1} pages: {len(own_up)} of our events, {len(events)} UK events, {len(confs)} conferences, "
          f"{len(news)} news, {len(articles)} articles, {len(opps)} opportunities -> {OUT}")
    if errors:
        print("Sources with errors (their items are missing this week):", ", ".join(errors))


def members_page() -> str:
    api = members_api()
    head = page_head("Members", "Free membership: your profile, suggestions picked for you, member exclusives and the members' directory.")
    if not api:
        body = head + """<section class="section"><div class="wrap"><div class="locked">
  <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M7 10V7a5 5 0 0 1 10 0v3h1a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1h1Zm2 0h6V7a3 3 0 0 0-6 0v3Z"/></svg>
  <div><h2>Member accounts are coming soon</h2><p>Soon you'll be able to create a free account, keep your profile and choices,
    and see member exclusives. Until then, you can still pick your interests on the <a href="for-you.html">For you</a> page
    (kept in your browser) and join our mailing list.</p>
  <div class="actions"><a class="btn btn-gold" href="join.html">Join the mailing list</a><a class="btn btn-line" href="for-you.html">For you</a></div></div>
</div></div></section>"""
        return layout("members.html", "Members", body, "The members' area of the Chadwick Institute Young Nuclear Network.", "members.html")

    def boxes(name, options):
        return "".join(f'<label><input type="checkbox" name="{name}" value="{esc(v)}" data-list> {esc(l)}</label>' for v, l in options)
    interests = [(FIELD_KEYS[f], f) for f, _ in FIELDS] + [("careers", "Careers and skills")]
    bodies = [(b, b) for b in ["Nuclear Institute", "Society for Radiological Protection", "Institute of Physics",
                               "IPEM", "British Nuclear Medicine Society", "Women in Nuclear UK", "Other"]]
    updates = [("events", "Our events"), ("digest", "The weekly events digest"), ("conferences", "Conferences and calls for abstracts"),
               ("opportunities", "PhDs, jobs and placements"), ("news", "News")]
    def field(name, label, purpose, kind="text", attrs="", options=None, wide=False):
        cls = "field wide" if wide else "field"
        if kind == "select":
            opts = '<option value="">Rather not say</option>' + "".join(f'<option value="{v}">{esc(l)}</option>' for v, l in options)
            ctl = f'<select name="{name}" {attrs}>{opts}</select>'
        elif kind == "area":
            ctl = f'<textarea name="{name}" rows="3" {attrs}></textarea>'
        else:
            ctl = f'<input name="{name}" type="{kind}" {attrs}>'
        return f'<label class="{cls}"><span>{esc(label)}</span>{ctl}<small class="why-field">{esc(purpose)}</small></label>'

    STATUS = [("undergraduate", "Undergraduate"), ("msc", "MSc student"), ("pgr", "PhD, MPhil or MRes student"), ("postdoc", "Postdoc or researcher"),
              ("staff", "University staff"), ("industry", "Working in industry"), ("other", "Other")]
    profile_form = f"""<form class="mailform member-form" data-profile novalidate>
  <h3>About you</h3><div class="grid">
    {field("full_name", "Full name", "Shown on your account and, if you choose, in the directory.", attrs='maxlength="120" autocomplete="name" required')}
    {field("username", "Username", "Fixed once chosen.", attrs='disabled')}
    {field("pronouns", "Pronouns (optional)", "So we get them right.", attrs='maxlength="30"')}
  </div>
  <h3>Study and work</h3><div class="grid">
    {field("status", "I am", "So we can suggest events at the right level.", "select", options=STATUS)}
    {field("department", "Department", "So we know which departments we reach.", attrs='maxlength="120"')}
    {field("organisation", "Organisation, if not the University", "For members from industry and elsewhere.", attrs='maxlength="120" autocomplete="organization"')}
    {field("year_of_study", "Year of study", "For year-specific events, such as first-year PhD sessions.", attrs='maxlength="30"')}
    {field("group_or_supervisor", "Research group or supervisor", "So we can connect people in related groups.", attrs='maxlength="120"')}
    {field("expected_finish", "Expected to finish", "So we can share jobs and fellowships at the right time.", attrs='maxlength="30" placeholder="e.g. September 2029"')}
  </div>
  <h3>Research and interests</h3><div class="grid">
    {field("research_area", "Research area", "To suggest talks and connect you with people working on similar things.", attrs='maxlength="200"', wide=True)}
    {field("bio", "A short bio", "Shown in the directory if you choose to be listed.", "area", attrs='maxlength="1200"', wide=True)}
  </div>
  <fieldset class="field"><legend>I'm interested in</legend><div class="boxes">{boxes("interests", interests)}</div>
    <small class="why-field">These choose your suggestions on this site.</small></fieldset>
  <div class="grid">
    {field("travel", "I'd travel to", "Suggestions only include places you'd go.", "select", options=[("anywhere", "Anywhere"), ("europe", "The UK and Europe"), ("uk", "The UK only"), ("online", "Online only")])}
    {field("orcid", "ORCID iD", "To link your publications.", attrs='pattern="\\d{{4}}-\\d{{4}}-\\d{{4}}-\\d{{3}}[\\dX]" placeholder="0000-0000-0000-0000"')}
    {field("linkedin", "LinkedIn profile", "Shown in the directory if you choose to be listed.", "url", attrs='placeholder="https://www.linkedin.com/in/..."')}
    {field("website", "Website", "Your group or personal page.", "url", attrs='placeholder="https://..."')}
  </div>
  <label class="agree wide"><input type="checkbox" name="learn_toggle"> <span>Learn from what I open on this site to improve my
    suggestions (the model runs in your browser and is saved to your account)</span></label>
  <h3>Mentoring and skills</h3><div class="grid">
    {field("skills", "Skills and expertise", "Separate with commas. For mentoring and for finding speakers.", attrs='data-csv placeholder="e.g. Geant4, gamma spectroscopy, Python"', wide=True)}
    {field("mentoring", "Mentoring", "For our mentor matching scheme.", "select", options=[("none", "Not for now"), ("want", "I'd like a mentor"), ("offer", "I'm happy to mentor someone"), ("both", "Both")])}
    {field("career_goals", "Career goals", "So we can suggest the right opportunities and mentors.", "area", attrs='maxlength="800"', wide=True)}
  </div>
  <fieldset class="field"><legend>Professional bodies I belong to</legend><div class="boxes">{boxes("professional_bodies", bodies)}</div>
    <small class="why-field">So we know which partnerships matter to members.</small></fieldset>
  <h3>Events and emails</h3>
  <fieldset class="field"><legend>Email me about</legend><div class="boxes">{boxes("email_updates", updates)}</div>
    <small class="why-field">You can change this at any time.</small></fieldset>
  <div class="grid">{field("heard_about_us", "How did you hear about us?", "So we know which publicity works.", attrs='maxlength="120"')}</div>
  <label class="agree wide"><input type="checkbox" name="needs_consent"> <span>I'm happy for the committee to keep my dietary and
    access needs, to plan events. (This can reveal health or beliefs, so we only keep it with your say-so, and delete it if you untick this.)</span></label>
  <div class="grid">
    {field("dietary", "Dietary needs", "For catering at events.", attrs='maxlength="300" data-needs')}
    {field("accessibility", "Access needs", "So every event works for you.", attrs='maxlength="500" data-needs')}
  </div>
  <h3>Directory</h3>
  <label class="agree wide"><input type="checkbox" name="in_directory"> <span>List me in the members' directory, so other
    members can see my name, pronouns, status, department, research area, skills, mentoring choice, LinkedIn and ORCID.</span></label>
  <div class="actions pf-save"><button class="btn btn-navy" type="submit">Save my profile</button>
    <span class="pf-dirty" data-dirty hidden>You have unsaved changes</span></div>
  <p class="form-msg hidden" role="status" data-msg></p>
</form>"""
    # each part of the profile in its own box, so the long form reads as short steps
    head_, *parts = profile_form.split("\n  <h3>")
    tail_ = parts[-1].split('\n  <div class="actions pf-save">', 1)
    parts[-1] = tail_[0]
    profile_form = (head_ + "".join(f'\n  <section class="pf-sec"><h3>{x}\n  </section>' for x in parts)
                    + '\n  <div class="actions pf-save">' + tail_[1])

    body = head + f"""
<section class="section"><div class="wrap members" data-members data-api="{esc(api)}">
  <div data-state="out" class="signin-grid">
    <p class="form-msg hidden" role="status" data-out-msg></p>
    <div class="tabs" role="tablist" data-tabs>
      <button type="button" role="tab" data-tab="signin" aria-selected="true">Sign in</button>
      <button type="button" role="tab" data-tab="create" aria-selected="false">Create a free account</button>
    </div>
    <form class="mailform auth" data-panel="signin" data-signin novalidate>
      <label class="field"><span>Email</span><input name="email" type="email" autocomplete="email" required></label>
      <label class="field"><span>Password</span><input name="password" type="password" autocomplete="current-password" required></label>
      <div class="actions"><button class="btn btn-navy" type="submit">Sign in</button>
        <button class="link-btn" type="button" data-forgot>Forgotten your password?</button></div>
      <p class="form-msg hidden" role="status" data-msg></p>
    </form>
    <form class="mailform auth hidden" data-panel="create" data-create novalidate>
      <p>Membership is free. Once your account exists you can fill in as much or as little of your profile as you like.</p>
      <label class="field"><span>Full name</span><input name="full_name" maxlength="120" autocomplete="name" required></label>
      <label class="field"><span>Username</span><input name="username" maxlength="30" autocomplete="username" required>
        <small class="why-field" data-username-msg>3 to 30 letters, numbers, dots, dashes or underscores. Fixed once chosen.</small></label>
      <label class="field"><span>Email</span><input name="email" type="email" autocomplete="email" required>
        <small class="why-field">You sign in with this.</small></label>
      <label class="field"><span>Password</span><input name="password" type="password" minlength="10" autocomplete="new-password" required>
        <small class="why-field">At least 10 characters. A few random words works well.</small></label>
      <label class="field"><span>Password again</span><input name="password2" type="password" minlength="10" autocomplete="new-password" required></label>
      <label class="hp" aria-hidden="true">Leave this empty <input name="website" tabindex="-1" autocomplete="off"></label>
      <label class="agree"><input type="checkbox" name="agree" required> <span>I've read the <a href="privacy.html#members">privacy notice</a>
        and I'm happy for the network to keep my account details.</span></label>
      <label class="agree"><input type="checkbox" name="mailing"> <span>Send me the network's emails about events and
        opportunities. You can stop them at any time.</span></label>
      <div class="actions"><button class="btn btn-navy" type="submit">Create my account</button></div>
      <p class="form-msg hidden" role="status" data-msg></p>
    </form>
    <aside class="perks"><h2>{TRAIL}With a free account you can</h2>
      <ul class="checks"><li><strong>Profile.</strong> Your interests and event needs, kept in one place.</li>
        <li><strong>Suggestions.</strong> Picks for you that follow you between devices.</li>
        <li><strong>Exclusives.</strong> Recordings, slides and opportunities for members.</li>
        <li><strong>Directory.</strong> Find other members, and choose whether to be listed.</li></ul>
      <p class="small muted">Free, and you can download or delete everything at any time.</p></aside>
  </div>

  <div data-state="recover" class="hidden">
    <form class="mailform auth" data-newpass novalidate><h2>Choose a new password</h2>
      <label class="field"><span>New password</span><input name="password" type="password" minlength="10" autocomplete="new-password" required></label>
      <div class="actions"><button class="btn btn-navy" type="submit">Save my new password</button></div>
      <p class="form-msg hidden" role="status" data-msg></p></form>
  </div>

  <div data-state="in" class="hidden">
    <header class="member-head">
      <span class="member-avatar" aria-hidden="true" data-initials></span>
      <div class="member-who"><h2>Hello, <span data-hello></span></h2>
        <p><span data-username></span> <span class="member-status" data-status></span></p></div>
      <button class="btn btn-line" type="button" data-signout>Sign out</button>
    </header>
    <p class="note hidden" data-pending>Welcome! Your profile is ready to fill in now. The directory and member exclusives open once the
      committee has approved your account, which we do every few days.</p>
    <div class="member-glance">
      <div class="glance"><p class="glance-k">Your profile</p>
        <div class="meter" role="progressbar" aria-label="Profile filled in" aria-valuemin="0" aria-valuemax="100" data-meter><i></i></div>
        <p class="glance-v" data-meter-text></p></div>
      <a class="glance glance-link" href="play.html"><p class="glance-k">Daily Nucleus</p>
        <p class="glance-big">Play today's set</p><p class="glance-v">Your scores are saved, and you can add friends and a daily reminder.</p></a>
    </div>
    <div class="member-body">
    <div class="tabs member-nav" role="tablist" aria-orientation="vertical" data-tabs>
      <button type="button" role="tab" data-tab="profile" aria-selected="true">Your profile</button>
      <button type="button" role="tab" data-tab="foryou" aria-selected="false">For you</button>
      <button type="button" role="tab" data-tab="exclusives" aria-selected="false">Member exclusives</button>
      <button type="button" role="tab" data-tab="directory" aria-selected="false">Directory</button>
      <button type="button" role="tab" data-tab="account" aria-selected="false">Account</button>
    </div>
    <div data-panel="profile">{profile_form}</div>
    <div data-panel="foryou" class="hidden">
      <p class="lead-in">Picked from your profile's interests and, if you've turned it on, from what you open.</p>
      <div class="list" data-suggestions data-limit="20"></div><p class="learned" data-learned></p></div>
    <div data-panel="exclusives" class="hidden"><div class="papers" data-exclusives><p class="empty">Loading.</p></div></div>
    <div data-panel="directory" class="hidden">
      <label class="search"><span class="small muted">Search</span><input type="search" data-dir-search placeholder="Name, research area or skill"></label>
      <ul class="committee directory" data-directory></ul></div>
    <div data-panel="account" class="hidden account">
      <p>Signed in as <strong data-email-now></strong>.</p>
      <form class="mailform auth" data-email-change novalidate><h3>Change email</h3>
        <label class="field"><span>New email</span><input name="email" type="email" autocomplete="email" required></label>
        <label class="field"><span>Your password</span><input name="password" type="password" autocomplete="current-password" required></label>
        <div class="actions"><button class="btn btn-line" type="submit">Change email</button></div><p class="form-msg hidden" role="status" data-msg></p></form>
      <form class="mailform auth" data-pass-change novalidate><h3>Change password</h3>
        <label class="field"><span>Current password</span><input name="current" type="password" autocomplete="current-password" required></label>
        <label class="field"><span>New password</span><input name="password" type="password" minlength="10" autocomplete="new-password" required></label>
        <div class="actions"><button class="btn btn-line" type="submit">Change password</button></div><p class="form-msg hidden" role="status" data-msg></p></form>
      <div class="mailform auth"><h3>Your data</h3><p>Download everything we hold about you, as a file.</p>
        <div class="actions"><button class="btn btn-line" type="button" data-download>Download my data</button></div></div>
      <form class="mailform auth danger" data-delete novalidate><h3>Delete my account</h3>
        <p>This deletes your account and profile straight away, and can't be undone. Enter your password to confirm.</p>
        <label class="field"><span>Your password</span><input name="password" type="password" autocomplete="current-password" required></label>
        <div class="actions"><button class="btn btn-line" type="submit">Delete my account</button></div><p class="form-msg hidden" role="status" data-msg></p></form>
    </div>
    </div>
  </div>
  <noscript><p class="note">The members' area needs JavaScript.</p></noscript>
</div></section>
<script src="assets/members.js?v={asset_v('members.js')}" defer></script>"""
    return layout("members.html", "Members", body, "Your free members' account: profile, suggestions, exclusives and directory.", "members.html")


def committee_section() -> str:
    """Meet the committee: each member with their role, studentship and bio (content/committee.csv; the
    relationships column is not shown). Long bios show their first sentence, with the rest under "Read more"."""
    f = CONTENT / "committee.csv"
    if not f.exists():
        return ""
    people = list(csv.DictReader(f.open(encoding="utf-8-sig")))

    def bio(text):
        if not text:
            return ""
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text.strip(), maxsplit=1)
        if len(text) < 170 or len(parts) < 2:
            return f'<p class="bio">{inline(text)}</p>'
        return (f'<p class="bio">{inline(parts[0])}</p><details class="more"><summary><span>Read more</span></summary>'
                f'<p class="bio">{inline(parts[1])}</p></details>')

    def card(m):
        initials = "".join(w[0] for w in m["name"].split()[:2]).upper()
        study = f'<p class="small muted">{esc(m["studentship"])}</p>' if m.get("studentship") else ""
        return (f'<li><div class="who"><span class="avatar" aria-hidden="true">{esc(initials)}</span>'
                f'<div><h3>{esc(m["name"])}</h3><p class="role">{esc(m["role"])}</p></div></div>{study}{bio(m.get("bio", ""))}</li>')
    cards = "".join(card(m) for m in people)
    return f"""<section class="section" id="committee"><div class="wrap">
  <div class="sec-head"><h2>{TRAIL}Meet the committee</h2></div>
  <p class="lead-in">We're PhD students who wanted a place for nuclear researchers at Liverpool to meet each other and the
    people they'll work with.</p>
  <ul class="committee">{cards}</ul>
</div></section>"""


def post_card(i: dict, kind: str) -> str:
    d = date_of(i.get("date"))
    by = f'<p class="byline">{esc(i["author"])}</p>' if i.get("author") else ""
    # a picture on top (image: file in content/images/, image_alt), or the logo on sand if there isn't one
    pic = (f'<img src="images/{esc(i["image"])}" alt="{esc(i.get("image_alt", ""))}" loading="lazy" decoding="async">'
           if i.get("image") else f'<div class="ph" aria-hidden="true">{LOGO}</div>')
    return (f'<article class="post"><a class="post-img" href="{kind}/{esc(i["slug"])}.html" tabindex="-1" aria-hidden="true">{pic}</a>'
            f'{f"<time datetime={d.isoformat()}>{fmt(d, False)}</time>" if d else ""}'
            f'<h3><a href="{kind}/{esc(i["slug"])}.html">{esc(i["title"])}</a></h3>{by}'
            f'<p class="muted">{inline(i.get("summary", ""))}</p></article>')


def main():
    sys.path.insert(0, str(HERE))
    offline = "--offline" in sys.argv
    if offline and (OUT / "events.json").exists():
        data = json.loads((OUT / "events.json").read_text(encoding="utf-8"))
        scraped, errors = [e for e in data["events"] if e["end"] >= TODAY.isoformat()], {}
        found_opps = data.get("opportunities", [])
        found_news = data.get("news", [])
    else:
        import scrape_events
        scraped, errors = scrape_events.collect()
        if errors and len(errors) == len(scrape_events.SOURCES):
            sys.exit("Every source failed: not publishing a site with no events")
        try:
            found_opps = scrape_events.scrape_opportunities()
        except Exception as e:                                  # opportunities are extra: never block the build
            print(f"Opportunities: {e}"); found_opps = []
        try:
            import scrape_news
            found_news, news_errors = scrape_news.collect()
            errors = {**errors, **{f"news: {k}": v for k, v in news_errors.items()}}
        except Exception as e:                                  # news is extra too
            print(f"News: {e}"); found_news = []
    # start from a clean site/ (keeping nothing old), then the assets and pictures
    OUT.mkdir(exist_ok=True)
    for old in sorted(OUT.rglob("*"), reverse=True):   # empty site/: files first, then the folders that will let go
        try:                                             # (OneDrive or a preview server can hold a folder open)
            old.rmdir() if old.is_dir() else old.unlink()
        except OSError:
            pass
    shutil.copytree(HERE / "assets", OUT / "assets", dirs_exist_ok=True)
    if (CONTENT / "images").exists():
        shutil.copytree(CONTENT / "images", OUT / "images", dirs_exist_ok=True)
    if VIDEOS.exists():                                  # talk recordings: video, poster and subtitle files
        (OUT / "videos").mkdir(exist_ok=True)
        for f in VIDEOS.iterdir():
            if f.suffix in (".mp4", ".jpg", ".vtt") and not ((OUT / "videos" / f.name).exists()
                                                           and (OUT / "videos" / f.name).stat().st_size == f.stat().st_size):
                shutil.copy2(f, OUT / "videos" / f.name)
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    (OUT / "events.json").write_text(json.dumps(
        {"scraped": dt.datetime.now().isoformat(timespec="minutes"), "errors": errors, "events": scraped, "opportunities": found_opps, "news": found_news},
        indent=1, ensure_ascii=False), encoding="utf-8")
    with open(OUT / "events.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=["start", "end", "org", "title", "location", "category", "url"], extrasaction="ignore")
        w.writeheader()
        w.writerows(scraped)
    build(scraped, errors, found_opps, found_news)


if __name__ == "__main__":
    main()
