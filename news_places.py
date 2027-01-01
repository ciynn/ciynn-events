"""
Where a news story happened, for the map on the News page: the first nuclear site, US state or country named in
its headline (else in the feed's short summary). Coordinates are approximate (to a few kilometres for sites, the
middle of the country for countries): enough to put a dot in the right place on a world map.

To teach it a new place, add it to SITES (most specific), STATES or COUNTRIES with its words and position.
"""
import re

# (place shown on the map, words that name it, latitude, longitude)
SITES = [
    # UK
    ("Sellafield and West Cumbria, UK", r"Sellafield|Windscale|Whitehaven|West Cumbria|Cumbria", 54.42, -3.50), ("Sizewell, UK", r"Sizewell", 52.21, 1.62),
    ("Hinkley Point, UK", r"Hinkley", 51.21, -3.13), ("Dounreay and Caithness, UK", r"Dounreay|Thurso|Caithness", 58.58, -3.75),
    ("Culham, UK", r"Culham|\bJET\b|\bMAST\b", 51.66, -1.23), ("Harwell, UK", r"Harwell", 51.57, -1.31),
    ("Heysham, UK", r"Heysham", 54.03, -2.92), ("Hartlepool, UK", r"Hartlepool", 54.63, -1.18),
    ("Torness, UK", r"Torness", 55.97, -2.41), ("Wylfa, UK", r"Wylfa|Anglesey", 53.42, -4.48),
    ("Trawsfynydd, UK", r"Trawsfynydd", 52.92, -3.95), ("Berkeley, UK", r"Berkeley Centre|Berkeley site", 51.69, -2.49),
    ("Oldbury, UK", r"Oldbury", 51.65, -2.57), ("Dungeness, UK", r"Dungeness", 50.91, 0.96),
    ("Bradwell, UK", r"Bradwell", 51.74, 0.90), ("Winfrith, UK", r"Winfrith", 50.68, -2.26),
    ("Springfields, UK", r"Springfields", 53.77, -2.80), ("Capenhurst, UK", r"Capenhurst", 53.26, -2.95),
    ("Chapelcross, UK", r"Chapelcross", 55.01, -3.23), ("Hunterston, UK", r"Hunterston", 55.72, -4.89),
    ("Barrow-in-Furness, UK", r"Barrow-in-Furness", 54.11, -3.23), ("West Burton, UK", r"West Burton|\bSTEP\b fusion", 53.36, -0.81),
    ("Warrington, UK", r"Warrington|Birchwood|Risley", 53.40, -2.55), ("Derby, UK", r"\bDerby\b|Raynesway", 52.92, -1.48),
    ("Liverpool, UK", r"Liverpool", 53.41, -2.98), ("Manchester, UK", r"Manchester", 53.48, -2.24),
    ("Aldermaston, UK", r"Aldermaston", 51.37, -1.15),
    # elsewhere
    ("Akkuyu, Türkiye", r"Akkuyu", 36.14, 33.54), ("Kudankulam, India", r"Kudankulam", 8.17, 77.71),
    ("Paks, Hungary", r"\bPaks\b", 46.57, 18.85), ("Borssele, Netherlands", r"Borssele", 51.43, 3.72),
    ("Kuosheng, Taiwan", r"Kuosheng", 25.20, 121.66), ("Zaporizhzhia, Ukraine", r"Zaporizh", 47.51, 34.59),
    ("Chornobyl, Ukraine", r"Chernobyl|Chornobyl", 51.39, 30.10), ("Fukushima, Japan", r"Fukushima", 37.42, 141.03),
    ("Kashiwazaki-Kariwa, Japan", r"Kashiwazaki", 37.43, 138.60), ("Flamanville, France", r"Flamanville", 49.54, -1.88),
    ("Cadarache, France", r"\bITER\b|Cadarache", 43.71, 5.76), ("Olkiluoto, Finland", r"Olkiluoto|Onkalo", 61.24, 21.44),
    ("Rooppur, Bangladesh", r"Rooppur", 24.07, 89.05), ("Sosnovy Bor, Russia", r"Leningrad (NPP|2|II)|Sosnovy Bor", 59.85, 29.04),
    ("El Dabaa, Egypt", r"Dabaa", 31.04, 28.44), ("Barakah, UAE", r"Barakah", 23.96, 52.26),
    ("Bushehr, Iran", r"Bushehr", 28.83, 50.89), ("Dukovany, Czech Republic", r"Dukovany", 49.09, 16.15),
    ("Temelín, Czech Republic", r"Temel[ií]n", 49.18, 14.38), ("Greifswald, Germany", r"Wendelstein|Greifswald", 54.07, 13.42),
    ("Sanmen, China", r"Sanmen", 29.10, 121.64), ("Vogtle, US", r"Vogtle", 33.14, -81.76),
    ("Beaver Valley, US", r"Beaver Valley", 40.62, -80.43), ("Idaho National Laboratory, US", r"Idaho National|\bINL\b|MARVEL", 43.52, -112.95),
    ("Oak Ridge, US", r"Oak Ridge|\bORNL\b", 35.93, -84.31), ("Palisades, US", r"Palisades", 42.32, -86.31),
    ("Diablo Canyon, US", r"Diablo Canyon", 35.21, -120.85), ("Kemmerer, US", r"Kemmerer|Natrium", 41.79, -110.54),
    ("Darlington, Canada", r"Darlington", 43.87, -78.72), ("Bruce, Canada", r"Bruce Power", 44.33, -81.60),
    ("Pickering, Canada", r"Pickering", 43.81, -79.07), ("Vienna, Austria", r"\bIAEA (headquarters|General Conference)\b", 48.23, 16.42),
]

STATES = [
    ("Pennsylvania, US", r"Pennsylvania", 40.9, -77.8), ("Texas, US", r"Texas", 31.5, -99.3), ("Wyoming, US", r"Wyoming", 43.0, -107.5),
    ("Tennessee, US", r"Tennessee", 35.8, -86.4), ("Idaho, US", r"Idaho", 44.4, -114.6), ("Michigan, US", r"Michigan", 44.3, -85.4),
    ("Illinois, US", r"Illinois", 40.0, -89.2), ("New York, US", r"New York", 42.9, -75.5), ("California, US", r"California", 37.2, -119.5),
    ("Colorado, US", r"Colorado", 39.0, -105.5), ("Virginia, US", r"(?<!West )Virginia", 37.5, -78.8), ("Ohio, US", r"\bOhio\b", 40.3, -82.8),
    ("South Carolina, US", r"South Carolina", 33.9, -80.9), ("North Carolina, US", r"North Carolina", 35.5, -79.4),
    ("Utah, US", r"\bUtah\b", 39.3, -111.7), ("New Mexico, US", r"New Mexico", 34.4, -106.1), ("Florida, US", r"Florida", 28.6, -82.4),
    ("Arizona, US", r"Arizona", 34.3, -111.7), ("Alabama, US", r"Alabama", 32.8, -86.8), ("Maryland, US", r"Maryland", 39.0, -76.8),
    ("Massachusetts, US", r"Massachusetts", 42.3, -71.8), ("Washington state, US", r"Washington State|Hanford", 46.6, -119.6),
]

COUNTRIES = [
    ("United Kingdom", r"\bUK\b|United Kingdom|Britain|British|England|English|Scotland|Scottish|Wales|Welsh", 54.0, -2.5),
    ("United States", r"\bU\.?S\.?A?\b(?! Nuclear Society)|United States|(?<!the )American(?! Nuclear Society)", 39.8, -98.6),
    ("Canada", r"Canad", 56.1, -106.3), ("France", r"France|French", 46.6, 2.4), ("Germany", r"German", 51.2, 10.4),
    ("Netherlands", r"Netherlands|Dutch", 52.2, 5.3), ("Belgium", r"Belgi", 50.6, 4.6), ("Switzerland", r"Switzerland|Swiss", 46.8, 8.2),
    ("Spain", r"\bSpain|Spanish", 40.3, -3.7), ("Italy", r"\bItal", 42.8, 12.6), ("Sweden", r"Swed", 62.2, 17.6),
    ("Finland", r"Finland|Finnish", 64.0, 26.0), ("Norway", r"Norw", 61.0, 9.0), ("Denmark", r"Denmark|Danish", 56.0, 9.5),
    ("Poland", r"Poland|Polish", 52.1, 19.4), ("Czech Republic", r"Czech", 49.8, 15.5), ("Slovakia", r"Slovak", 48.7, 19.7),
    ("Hungary", r"Hungar", 47.2, 19.5), ("Romania", r"Romania", 45.9, 24.9), ("Bulgaria", r"Bulgaria", 42.7, 25.5),
    ("Slovenia", r"Sloven", 46.1, 14.8), ("Estonia", r"Estonia", 58.6, 25.0), ("Lithuania", r"Lithuania", 55.2, 23.9),
    ("Ukraine", r"Ukrain", 49.0, 31.4), ("Russia", r"Russia|Rosatom", 56.0, 38.0), ("Belarus", r"Belarus", 53.7, 28.0),
    ("Türkiye", r"Turkey|Türkiye|Turkish", 39.0, 35.2), ("Armenia", r"Armenia", 40.1, 45.0), ("Kazakhstan", r"Kazakh", 48.0, 67.0),
    ("Uzbekistan", r"Uzbek", 41.4, 64.6), ("Iran", r"\bIran", 32.4, 53.7), ("Israel", r"Israel", 31.0, 34.9),
    ("Saudi Arabia", r"Saudi", 23.9, 45.1), ("UAE", r"\bUAE\b|Emirates", 23.4, 53.8), ("Egypt", r"Egypt", 26.8, 30.8),
    ("Jordan", r"Jordan", 30.6, 36.2), ("South Africa", r"South Africa", -30.6, 22.9), ("Ghana", r"Ghana", 7.9, -1.0),
    ("Kenya", r"Kenya", 0.0, 37.9), ("Nigeria", r"Nigeria", 9.1, 8.7), ("Sudan", r"\bSudan", 15.5, 30.2),
    ("Rwanda", r"Rwanda", -1.9, 29.9), ("Morocco", r"Morocc", 31.8, -7.1), ("India", r"\bIndia(n)?\b", 22.0, 79.0),
    ("Pakistan", r"Pakistan", 30.4, 69.3), ("Bangladesh", r"Bangladesh", 23.7, 90.4), ("Nepal", r"Nepal", 28.4, 84.1),
    ("China", r"China|Chinese|\bCNNC\b|\bCGN\b|Hualong", 35.9, 104.2), ("Japan", r"Japan", 36.2, 138.3),
    ("South Korea", r"(?<!North )Korea|\bKHNP\b", 36.5, 127.9), ("Taiwan", r"Taiwan|Taipower", 23.7, 121.0),
    ("Vietnam", r"Vietnam|Viet Nam", 14.1, 108.3), ("Philippines", r"Philippin", 12.9, 121.8), ("Indonesia", r"Indonesia", -2.5, 118.0),
    ("Malaysia", r"Malaysia", 4.2, 102.0), ("Thailand", r"Thai", 15.9, 100.99), ("Australia", r"Australia", -25.3, 133.8),
    ("New Zealand", r"New Zealand", -41.0, 174.0), ("Brazil", r"Brazil", -14.2, -51.9), ("Argentina", r"Argentin", -38.4, -63.6),
    ("Mexico", r"Mexic", 23.6, -102.5), ("Chile", r"\bChile", -35.7, -71.5), ("Mongolia", r"Mongolia", 46.9, 103.8),
]
_ALL = [(n, re.compile(rx), la, lo) for group in (SITES, STATES, COUNTRIES) for n, rx, la, lo in group]


def _first(text: str):
    """The earliest-mentioned place in the text; at the same position, the more specific one (sites before countries)."""
    best = None
    for i, (name, rx, lat, lon) in enumerate(_ALL):
        m = rx.search(text)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), name, lat, lon)
    return best


def locate(title: str, summary: str = "", region: str = "") -> tuple[str, float, float] | None:
    """(place, lat, lon) for a story, or None if it names nowhere we know. A site anywhere in the headline beats a
    country that happens to come first ("Sellafield ... UK" -> Sellafield); failing the headline, the summary."""
    for text in (title, summary):
        if not text:
            continue
        sites = [(rx.search(text).start(), n, la, lo) for n, rx, la, lo in _ALL[:len(SITES) + len(STATES)] if rx.search(text)]
        hit = min(sites) if sites else _first(text)
        if hit:
            return hit[1], hit[2], hit[3]
    if region == "uk":                                   # a UK body's news with no place named
        return "United Kingdom", 54.0, -2.5
    return None
