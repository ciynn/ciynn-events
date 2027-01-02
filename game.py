"""
Daily Nucleus: the puzzles for the daily game on play.html.

Each puzzle is a prompt with a set of accepted answers. Every answer scores 1 to 3 points (rarer answers score
more) and one hidden answer, the Isomer, scores a bonus. The nuclide puzzles come from the IAEA Live Chart of
Nuclides (content/game/ground_states.csv); the element puzzles are lists checked by hand.

    puzzles()    every puzzle, in the order the days go through them (the same list on every build)

The page picks today's puzzle in the visitor's browser from the date in London, so the game changes at midnight
without a rebuild. Keep the order stable: puzzle n is always day n (counted from START), so adding puzzles
means appending them to the end of their kind's list, never reshuffling.
"""
import csv
import hashlib
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "content" / "game" / "ground_states.csv"
START = "2027-01-02"   # day 1

NAMES = """hydrogen helium lithium beryllium boron carbon nitrogen oxygen fluorine neon sodium magnesium aluminium silicon
phosphorus sulfur chlorine argon potassium calcium scandium titanium vanadium chromium manganese iron cobalt nickel copper
zinc gallium germanium arsenic selenium bromine krypton rubidium strontium yttrium zirconium niobium molybdenum technetium
ruthenium rhodium palladium silver cadmium indium tin antimony tellurium iodine xenon caesium barium lanthanum cerium
praseodymium neodymium promethium samarium europium gadolinium terbium dysprosium holmium erbium thulium ytterbium lutetium
hafnium tantalum tungsten rhenium osmium iridium platinum gold mercury thallium lead bismuth polonium astatine radon francium
radium actinium thorium protactinium uranium neptunium plutonium americium curium berkelium californium einsteinium fermium
mendelevium nobelium lawrencium rutherfordium dubnium seaborgium bohrium hassium meitnerium darmstadtium roentgenium
copernicium nihonium flerovium moscovium livermorium tennessine oganesson""".split()
SYMBOLS = """H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr
Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl
Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og""".split()
ALIASES = {"Al": ["aluminum"], "S": ["sulphur"], "Cs": ["cesium"], "W": ["wolfram"]}
Z = {s: i + 1 for i, s in enumerate(SYMBOLS)}

# how well known each element is: 1 point for these, 3 for the obscure ones, 2 for the rest
COMMON = set("""H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Ti Cr Mn Fe Co Ni Cu Zn As Br Kr Sr Ag Sn I Xe Cs Ba
W Pt Au Hg Pb Ra Rn U Pu""".split())
OBSCURE = set("""Sc Ga Ge Rb Y Nb Ru Rh In Te Pr Sm Gd Tb Dy Ho Er Tm Yb Lu Hf Ta Re Os Tl Tc Pm At Ac Pa Np Bk
Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og""".split())

# radioactive isotopes most people in the field have heard of (1 point in the half-life puzzles)
FAMOUS = set("""H3 Be10 C14 F18 Na22 Al26 P32 Cl36 K40 Ca41 Fe55 Co60 Ni63 Ga67 Se75 Kr85 Sr90 Y90 Tc99 In111 I125 I131
Xe133 Cs137 Sm153 Lu177 Ir192 Tl201 Po210 Rn222 Ra223 Ra226 Ac225 Th229 Th232 U233 U235 U238 Np237 Pu238 Pu239 Am241
Cm244 Cf252 Co57 Ba133 Cs134 Eu152 Mn54 Zn65 Cr51 Fe59 Sr89 Pb210 Bi207 Ge68 Cd109 Sn113 Am243 I129""".split())

# element puzzles checked by hand: (prompt, symbols)
ELEMENT_LISTS = [
    ("Name an element named after a place", "Sc Ga Ge Sr Y Ru Tb Er Yb Ho Tm Lu Hf Re Eu Po Fr Am Bk Cf Db Hs Ds Nh Mc Ts Lv"),
    ("Name a noble gas", "He Ne Ar Kr Xe Rn Og"),
    ("Name an element whose symbol doesn't come from its English name", "Na K Fe Cu Ag Sn Sb W Au Hg Pb"),
    ("Name a lanthanide", "La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu"),
    ("Name an element named after a person", "Sm Gd Cm Es Fm Md No Lr Rf Sg Bh Mt Rg Cn Fl Og"),
    ("Name an element that is a gas at room temperature", "H He N O F Ne Cl Ar Kr Xe Rn"),
    ("Name an actinide", "Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr"),
    ("Name an element with a one-letter symbol", "H B C N O F P S K V Y I W U"),
    ("Name a halogen", "F Cl Br I At Ts"),
    ("Name an element named after a planet, moon, asteroid or the Sun", "He Se Te Ce Pd U Np Pu"),
    ("Name an alkali metal", "Li Na K Rb Cs Fr"),
    ("Name an element whose proton number is a magic number", "He O Ca Ni Sn Pb"),
    ("Name an alkaline earth metal", "Be Mg Ca Sr Ba Ra"),
]


def _nuclides():
    with open(DATA, encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(line for line in fh if not line.startswith("#"))]
    out = []
    for r in rows:
        z, n = int(r["z"]), int(r["n"])
        if not 1 <= z <= 118:
            continue
        sec = float(r["half_life_sec"]) if r["half_life_sec"] else None
        out.append({"sym": r["symbol"], "z": z, "a": z + n, "stable": r["half_life"] == "STABLE",
                    "abund": float(r["abundance"]) if r["abundance"] else None, "sec": sec})
    return out


def _seeded(key: str) -> random.Random:
    return random.Random(int(hashlib.sha256(key.encode()).hexdigest()[:12], 16))


def _element_puzzle(pid: str, prompt: str, syms: list[str], notes: dict | None = None) -> dict:
    pts = {s: 1 if s in COMMON else 3 if s in OBSCURE else 2 for s in syms}
    top = max(pts.values())
    gem = _seeded(pid).choice(sorted(s for s in syms if pts[s] == top))
    return {"id": pid, "kind": "element", "prompt": prompt,
            "answers": [{"k": s, "label": f"{NAMES[Z[s] - 1].capitalize()} ({s})", "pts": pts[s],
                         **({"note": notes[s]} if notes and s in notes else {})} for s in syms],
            "gem": gem}


def _fmt_half_life(sec: float) -> str:
    year = 365.25 * 86400
    if sec >= 1e12 * year:                                 # 2.0 × 10¹⁹ years
        m, e = f"{sec / year:.1e}".split("e")
        return f"{m} × 10{str(int(e)).translate(str.maketrans('0123456789', '⁰¹²³⁴⁵⁶⁷⁸⁹'))} years"
    for unit, size in (("billion years", 1e9 * year), ("million years", 1e6 * year), ("years", year), ("days", 86400)):
        if sec >= size:
            v = sec / size
            return f"{v:.3g} {unit}" if v < 1000 else f"{v:,.0f} {unit}"
    return f"{sec:.3g} s"


def puzzles() -> list[dict]:
    nuc = _nuclides()
    by_el: dict[str, list] = {}
    for x in nuc:
        by_el.setdefault(x["sym"], []).append(x)

    natural, halflife = [], []
    for sym in SYMBOLS:
        iso = by_el.get(sym, [])
        name = NAMES[Z[sym] - 1]
        nat = sorted((x for x in iso if x["abund"]), key=lambda x: x["a"])
        if 3 <= len(nat) <= 10:
            gem = min(nat, key=lambda x: x["abund"])
            natural.append({"id": f"nat-{sym}", "kind": "isotope", "el": sym, "name": name,
                            "prompt": f"Name an isotope of {name} found in nature",
                            "answers": [{"k": str(x["a"]), "label": f"{sym}-{x['a']}",
                                         "note": f"{x['abund']:.3g}% of natural {name}",
                                         "pts": 1 if x["abund"] > 10 else 2 if x["abund"] > 1 else 3} for x in nat],
                            "gem": str(gem["a"])})
        hot = sorted((x for x in iso if not x["stable"] and x["sec"] and x["sec"] > 86400 and not x["abund"]),
                     key=lambda x: x["a"])
        if 3 <= len(hot) <= 12 and Z[sym] <= 100:
            gem = min(hot, key=lambda x: x["sec"])       # the one that only just makes the cut
            halflife.append({"id": f"hl-{sym}", "kind": "isotope", "el": sym, "name": name,
                             "prompt": f"Name a radioactive isotope of {name} with a half-life longer than a day",
                             "answers": [{"k": str(x["a"]), "label": f"{sym}-{x['a']}",
                                          "note": f"half-life {_fmt_half_life(x['sec'])}",
                                          "pts": 1 if f"{sym}{x['a']}" in FAMOUS else 2 if x["sec"] > 365.25 * 86400 else 3}
                                         for x in hot],
                             "gem": str(gem["a"])})

    elements = [_element_puzzle(f"el-{i}", p, s.split()) for i, (p, s) in enumerate(ELEMENT_LISTS)]
    none_stable = [s for s in SYMBOLS[:100] if not any(x["stable"] for x in by_el.get(s, []))]
    one_stable = [s for s in SYMBOLS if sum(x["stable"] for x in by_el.get(s, [])) == 1]
    longest = {s: max((x for x in by_el[s] if x["sec"]), key=lambda x: x["sec"]) for s in none_stable}
    only = {s: next(x for x in by_el[s] if x["stable"]) for s in one_stable}
    elements.insert(3, _element_puzzle("el-nostable", "Name an element, up to fermium, with no stable isotope", none_stable,
                                       {s: f"longest-lived: {s}-{x['a']}, {_fmt_half_life(x['sec'])}" for s, x in longest.items()}))
    elements.insert(8, _element_puzzle("el-onestable", "Name an element with exactly one stable isotope", one_stable,
                                       {s: f"stable isotope: {s}-{x['a']}" for s, x in only.items()}))

    # a fixed shuffle of each kind, then take turns: element, natural isotopes, half-lives, ...
    for key, lst in (("nat", natural), ("hl", halflife)):
        _seeded("daily-nucleus-" + key).shuffle(lst)
    order, queues = [], [elements, natural, halflife]
    while any(queues):
        for q in queues:
            if q:
                order.append(q.pop(0))
    return order


if __name__ == "__main__":
    ps = puzzles()
    kinds = {}
    for p in ps:
        kinds[p["id"].split("-")[0]] = kinds.get(p["id"].split("-")[0], 0) + 1
    print(len(ps), "puzzles", kinds)
    for p in ps[:8]:
        print(f'{p["prompt"]}: {len(p["answers"])} answers, Isomer {p["gem"]}')
