"""
Daily Nucleus: the questions for the daily game on play.html.

Five questions a day. Each has many right answers, scored by how rare they are (1 to 3 points), and one hidden
rarest answer, the Isomer, worth 5. A player gets three guesses per question and scores their rarest answer.

    content/game/questions.txt        questions written by hand (power stations, reactors, fusion, people, ...)
    content/game/ground_states.csv    IAEA Live Chart of Nuclides data, for the isotope questions made here

    puzzles()    every question
    days()       for each day from START, the five questions (indexes into puzzles())

The page picks the day in the visitor's browser from the date in London, so it changes at midnight without a
rebuild. Add questions at the end of questions.txt; inserting them earlier reshuffles the days to come.
"""
import csv
import hashlib
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "content" / "game" / "ground_states.csv"
QUESTIONS = HERE / "content" / "game" / "questions.txt"
SETS = 50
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
    ("Name an element in the same group as carbon", "C Si Ge Sn Pb Fl"),
    ("Name an element in the same group as oxygen", "O S Se Te Po Lv"),
    ("Name an element in the same group as nitrogen", "N P As Sb Bi Mc"),
    ("Name a transition metal from scandium to zinc", "Sc Ti V Cr Mn Fe Co Ni Cu Zn"),
    ("Name an element named after a figure from mythology", "Ti V Nb Pm Ta Th"),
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
    return {"id": pid, "kind": "element", "topic": "Elements", "prompt": prompt,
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


# elements whose isotopes make fair questions (well known, and not too many isotopes to be sure of)
FAMILIAR = """H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Ti Cr Mn Fe Co Ni Cu Zn Se Br Kr Rb Sr Zr Mo Tc Ag
Cd Sn Sb I Xe Cs Ba Ce Nd Sm Eu Gd W Pt Au Hg Tl Pb Bi Po Rn Ra Th U Pu Am""".split()
H_NAMES = {1: "protium", 2: "deuterium", 3: "tritium"}


def _label(sym: str, a: int) -> str:
    return f"{sym}-{a} ({H_NAMES[a]})" if sym == "H" and a in H_NAMES else f"{sym}-{a}"


def _iso_note(x: dict, name: str) -> str:
    if x["abund"]:
        return f"{x['abund']:.3g}% of natural {name}" + ("" if x["stable"] else f", half-life {_fmt_half_life(x['sec'])}")
    if x["stable"]:
        return "stable"
    return f"half-life {_fmt_half_life(x['sec'])}" if x["sec"] else "half-life not measured"


def puzzles() -> dict:
    nuc = _nuclides()
    by_el: dict[str, list] = {}
    for x in nuc:
        by_el.setdefault(x["sym"], []).append(x)

    anyiso, natural, halflife = [], [], []
    for sym in FAMILIAR:
        iso = sorted(by_el.get(sym, []), key=lambda x: x["a"])
        name = NAMES[Z[sym] - 1]
        base = {"kind": "isotope", "topic": "Isotopes", "el": sym, "name": name}
        # any isotope at all: almost any sensible guess is right; the Isomer is the heaviest one known
        heaviest = iso[-1]
        anyiso.append({**base, "id": f"any-{sym}", "prompt": f"Name an isotope of {name}",
                       "answers": [{"k": str(x["a"]), "label": _label(sym, x["a"]),
                                    "note": _iso_note(x, name) + ("; the heaviest known" if x is heaviest else ""),
                                    "pts": 1 if (x["abund"] and x["abund"] >= 10) or f"{sym}{x['a']}" in FAMOUS
                                    else 2 if x["abund"] or x["stable"] or (x["sec"] and x["sec"] >= 86400) else 3}
                                   for x in iso],
                       "gem": str(heaviest["a"])})
        nat = [x for x in iso if x["abund"]]
        if 2 <= len(nat) <= 10:
            gem = min(nat, key=lambda x: x["abund"])
            natural.append({**base, "id": f"nat-{sym}", "prompt": f"Name an isotope of {name} found in nature",
                            "answers": [{"k": str(x["a"]), "label": _label(sym, x["a"]), "note": _iso_note(x, name),
                                         "pts": 1 if x["abund"] > 10 else 2 if x["abund"] > 1 else 3} for x in nat],
                            "gem": str(gem["a"])})
        hot = [x for x in iso if not x["stable"] and x["sec"] and x["sec"] > 86400 and not x["abund"]]
        if 2 <= len(hot) <= 12:
            gem = min(hot, key=lambda x: x["sec"])       # the one that only just makes the cut
            halflife.append({**base, "id": f"hl-{sym}",
                             "prompt": f"Name a radioactive isotope of {name} with a half-life longer than a day",
                             "answers": [{"k": str(x["a"]), "label": _label(sym, x["a"]), "note": _iso_note(x, name),
                                          "pts": 1 if f"{sym}{x['a']}" in FAMOUS else 2 if x["sec"] > 365.25 * 86400 else 3}
                                         for x in hot],
                             "gem": str(gem["a"])})

    elements = [_element_puzzle(f"el-{i}", p, s.split()) for i, (p, s) in enumerate(ELEMENT_LISTS)]
    none_stable = [s for s in SYMBOLS[:100] if not any(x["stable"] for x in by_el.get(s, []))]
    one_stable = [s for s in SYMBOLS if sum(x["stable"] for x in by_el.get(s, [])) == 1]
    longest = {s: max((x for x in by_el[s] if x["sec"]), key=lambda x: x["sec"]) for s in none_stable}
    only = {s: next(x for x in by_el[s] if x["stable"]) for s in one_stable}
    elements.append(_element_puzzle("el-nostable", "Name an element, up to fermium, with no stable isotope", none_stable,
                                    {s: f"longest-lived: {s}-{x['a']}, {_fmt_half_life(x['sec'])}" for s, x in longest.items()}))
    elements.append(_element_puzzle("el-onestable", "Name an element with exactly one stable isotope", one_stable,
                                    {s: f"stable isotope: {s}-{x['a']}" for s, x in only.items()}))
    elements.append(_element_puzzle("el-transu", "Name an element heavier than uranium", SYMBOLS[92:]))
    natural_radio = "Tc Pm Bi Po At Rn Fr Ra Ac Th Pa U Np Pu".split()
    elements.append(_element_puzzle("el-natradio", "Name an element with no stable isotopes that is found in nature", natural_radio,
                                    {"Tc": "traces, from uranium fission", "Pm": "traces, from uranium fission",
                                     "Np": "traces, in uranium ores", "Pu": "traces, in uranium ores",
                                     "Bi": "Bi-209 decays, with a half-life a billion times the age of the Universe"}))
    # "an element whose symbol starts with C", for letters with plenty of two-letter symbols
    for letter in "CSNPBAMTRHGLFED":
        syms = [x for x in SYMBOLS if len(x) == 2 and x[0] == letter]
        if len(syms) >= 3:
            elements.append(_element_puzzle(f"el-letter-{letter}", f"Name an element with a two-letter symbol starting with {letter}", syms))

    for key, lst in (("any", anyiso), ("nat", natural), ("hl", halflife)):
        _seeded("daily-nucleus-" + key).shuffle(lst)
    isotopes = []
    while anyiso or natural or halflife:               # two easy "any isotope" questions for each of the others
        for lst in (anyiso, natural, anyiso, halflife):
            if lst:
                isotopes.append(lst.pop(0))
    return {"written": written(), "element": elements, "isotope": isotopes}


def written() -> list[dict]:
    """The questions in questions.txt."""
    out, q = [], None
    for n, line in enumerate(QUESTIONS.read_text(encoding="utf-8").splitlines(), 1):
        line = line.rstrip()
        if not line or line.startswith("# ") or line == "#":
            continue
        if line.startswith("## "):
            q = {"id": f"q-{len(out) + 1}", "kind": "text", "topic": "", "prompt": line[3:].strip(), "answers": [], "gem": None}
            out.append(q)
            continue
        if q is None:
            raise ValueError(f"questions.txt line {n}: an answer before the first question")
        if line.startswith(("topic:", "kind:")):
            key, val = line.split(":", 1)
            q[key] = val.strip()
            continue
        text, _, note = line.partition("#")
        head, _, rest = text.strip().partition(" ")
        star = head.startswith("*")
        if not head.lstrip("*").isdigit() or int(head.lstrip("*")) not in (1, 2, 3):
            raise ValueError(f"questions.txt line {n}: start with 1, 2 or 3 (points): {line!r}")
        names = [x.strip() for x in rest.split("|") if x.strip()]
        a = {"k": names[0], "label": names[0], "pts": int(head.lstrip("*"))}
        if q["kind"] == "element":
            if names[0] not in Z:
                raise ValueError(f"questions.txt line {n}: {names[0]!r} isn't an element symbol")
            a["label"] = f"{NAMES[Z[names[0]] - 1].capitalize()} ({names[0]})"
        elif q["kind"] == "text" and len(names) > 1:
            a["aka"] = names[1:]
        if note.strip():
            a["note"] = note.strip()
        q["answers"].append(a)
        if star:
            q["gem"] = a["k"]
    for q in out:
        if len(q["answers"]) < 3:
            raise ValueError(f"questions.txt: {q['prompt']!r} needs at least three answers")
        if not q["gem"]:
            top = max(a["pts"] for a in q["answers"])
            q["gem"] = _seeded(q["id"]).choice([a["k"] for a in q["answers"] if a["pts"] == top])
    return out


def build() -> dict:
    """Everything the page needs: the questions, and the 50 sets of five (set n is played on day n)."""
    groups = puzzles()
    w = groups["written"]
    old, new = w[:40], w[40:]                          # mix the easier new questions in with the first ones
    written_order = [q for pair in zip(new, old) for q in pair] + new[len(old):] + old[len(new):]
    allq = groups["written"] + groups["element"] + groups["isotope"]
    index = {id(p): i for i, p in enumerate(allq)}
    iso, els = list(groups["isotope"]), list(groups["element"])

    def take_iso(used_els):
        for n, q in enumerate(iso):                    # never two questions on the same element in one set
            if q["el"] not in used_els:
                used_els.add(q["el"])
                return iso.pop(n)
        if not iso:
            raise ValueError("not enough isotope questions for 50 sets")
        return iso.pop(0)

    sets = []
    for n in range(SETS):
        used: set = set()
        a = written_order[n]
        b = els[n] if n < len(els) else take_iso(used)
        extra = written_order[SETS + n] if SETS + n < len(written_order) else take_iso(used)
        sets.append([index[id(q)] for q in (a, take_iso(used), b, extra, take_iso(used))])
    return {"puzzles": allq, "sets": sets}


if __name__ == "__main__":
    b = build()
    used = {i for st in b["sets"] for i in st}
    print(len(b["puzzles"]), "questions,", len(b["sets"]), "sets,", len(used), "used")
    for st in b["sets"][:3]:
        for i in st:
            p = b["puzzles"][i]
            print(f'  [{p["topic"]}] {p["prompt"]}: {len(p["answers"])} answers, Isomer {p["gem"]}')
        print()
