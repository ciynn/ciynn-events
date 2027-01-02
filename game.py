"""
Daily Nucleus: the questions for the daily game on play.html.

Five questions a day, one guess each. Every question has at least 25 right answers (MIN_ANSWERS), scored by how
rare they are (1 to 3 points), and one hidden rarest answer, the Isomer, worth 5. Questions with fewer answers are
left out of the game.

    content/game/questions.txt        questions written by hand (power stations, reactors, fusion, people, ...)
    content/game/ground_states.csv    IAEA Live Chart of Nuclides data, for the isotope questions made here

    puzzles()    every question, grouped
    build()      the questions and the 50 sets of five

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
SETS = 30
MIN_ANSWERS = 25
START = "2027-01-02"   # day 1
# the isotope questions: only elements people across the nuclear industry (medicine, energy, protection, regulation) know
ISOTOPE_ELEMENTS = "U I Cs Co Sr Rn Tc Ra Th Po Xe Kr Ir Lu Pb K Mo".split()
# sets people have already played, kept exactly as they were when the question list changes (set 1 first)
PINNED = [
    ["Name a UK nuclear site: a power station, lab, or fuel, defence or waste site", "Name a chemical element found in the human body",
     "Name a type of radiation", "Name an isotope of uranium", "Name a word or name associated with Chernobyl"],
]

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
    ("Name a lanthanide or an actinide", "La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr"),
    ("Name an element made inside a nuclear reactor, by fission or by neutron capture",
     "H He C N Ar Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce "
     "Pr Nd Pm Sm Eu Gd Tb Dy Np Pu Am Cm Bk Cf"),
    ("Name an element named after a person, a god or something in space",
     "Th Ti Pm V Nb Ta He Se Te Ce Pd U Np Pu Hg Sm Gd Cm Es Fm Md No Lr Rf Sg Bh Mt Rg Cn Fl Og"),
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
        if not (r["half_life"] or r.get("discovery")):       # predicted but never seen (the table lists those too)
            continue
        sec = float(r["half_life_sec"]) if r["half_life_sec"] else None
        disc = r.get("discovery") or ""
        out.append({"sym": r["symbol"], "z": z, "n": n, "a": z + n, "stable": r["half_life"] == "STABLE",
                    "abund": float(r["abundance"]) if r["abundance"] else None, "sec": sec,
                    "disc": int(disc) if disc.isdigit() else None})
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


def _pts(x: dict) -> int:
    """How well known a nuclide is: 1 famous or abundant, 2 stable, natural or long-lived, 3 the rest."""
    if (x["abund"] and x["abund"] >= 10) or f"{x['sym']}{x['a']}" in FAMOUS:
        return 1
    return 2 if x["abund"] or x["stable"] or (x["sec"] and x["sec"] >= 86400) else 3


def puzzles() -> dict:
    nuc = _nuclides()
    by_el: dict[str, list] = {}
    for x in nuc:
        by_el.setdefault(x["sym"], []).append(x)

    # "Name an isotope of X", only for elements everyone in the industry has heard of; the Isomer is the heaviest known
    anyiso = []
    for sym in ISOTOPE_ELEMENTS:
        iso = sorted(by_el.get(sym, []), key=lambda x: x["a"])
        if len(iso) < MIN_ANSWERS:
            continue
        name = NAMES[Z[sym] - 1]
        heaviest = iso[-1]
        anyiso.append({"kind": "isotope", "topic": "Isotopes", "el": sym, "name": name, "id": f"any-{sym}",
                       "prompt": f"Name an isotope of {name}",
                       "answers": [{"k": str(x["a"]), "label": _label(sym, x["a"]),
                                    "note": _iso_note(x, name) + ("; the heaviest known" if x is heaviest else ""),
                                    "pts": _pts(x)} for x in iso],
                       "gem": str(heaviest["a"])})

    # element questions
    elements = [_element_puzzle(f"el-{i}", p, s.split()) for i, (p, s) in enumerate(ELEMENT_LISTS)]
    none_stable = [s for s in SYMBOLS if not any(x["stable"] for x in by_el.get(s, []))]
    longest = {s: max((x for x in by_el[s] if x["sec"]), key=lambda x: x["sec"]) for s in none_stable if by_el.get(s)}
    elements.append(_element_puzzle("el-nostable", "Name a radioactive element: one with no stable isotopes", none_stable,
                                    {s: f"longest-lived: {s}-{x['a']}, {_fmt_half_life(x['sec'])}" for s, x in longest.items()}))
    elements.append(_element_puzzle("el-transu", "Name an element heavier than uranium", SYMBOLS[92:]))
    transition = SYMBOLS[20:30] + SYMBOLS[38:48] + SYMBOLS[71:80] + SYMBOLS[103:112]
    elements.append(_element_puzzle("el-transition", "Name a transition metal", transition))
    elements.append(_element_puzzle("el-ium", "Name an element whose English name ends in -ium",
                                    [s for s in SYMBOLS if NAMES[Z[s] - 1].endswith("ium")]))
    elements.append(_element_puzzle("el-heavy", "Name an element heavier than iron", SYMBOLS[26:]))
    elements.append(_element_puzzle("el-light30", "Name an element with an atomic number of 30 or less", SYMBOLS[:30]))
    elements.append(_element_puzzle("el-any", "Name a chemical element", SYMBOLS))
    elements.append(_element_puzzle("el-two", "Name an element with a two-letter symbol", [s for s in SYMBOLS if len(s) == 2]))
    elements.append(_element_puzzle("el-first2", "Name an element whose symbol is the first two letters of its name",
                                    [s for s in SYMBOLS if len(s) == 2 and NAMES[Z[s] - 1][:2] == s.lower()]))
    elements = [e for e in elements if len(e["answers"]) >= MIN_ANSWERS]

    for key, lst in (("any", anyiso), ("el", elements)):
        _seeded("daily-nucleus-" + key).shuffle(lst)
    return {"written": [q for q in written() if len(q["answers"]) >= MIN_ANSWERS],
            "isotope": anyiso, "element": elements}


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
        if line.startswith(("topic:", "kind:", "theme:")):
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
    """Everything the page needs: the questions, and the 50 sets of five (set n is played on day n).

    Each kind of question (nuclear and work, general knowledge, isotope, element) is spread evenly through the
    50 sets, so every set is a mix. No question is used twice, and the written questions in a set have
    different topics.
    """
    g = puzzles()
    _seeded("daily-nucleus-written").shuffle(g["written"])
    by_prompt = {q["prompt"]: q for k in ("written", "isotope", "element") for q in g[k]}
    missing = [t for ps in PINNED for t in ps if t not in by_prompt]
    if missing:
        raise ValueError(f"pinned questions not found: {missing}")
    pinned = [[by_prompt[t] for t in ps] for ps in PINNED]
    used = {id(q) for ps in pinned for q in ps}
    free = {k: [q for q in g[k] if id(q) not in used] for k in ("written", "isotope", "element")}
    pools = [[q for q in free["written"] if q.get("theme") != "general"],   # nuclear and work questions
             [q for q in free["written"] if q.get("theme") == "general"],   # lighter questions
             free["isotope"], free["element"]]
    allq = [q for ps in pinned for q in ps] + [q for pl in pools for q in pl]
    need = (SETS - len(PINNED)) * 5
    if len(allq) - len(used) < need:
        raise ValueError(f"{len(allq)} questions with {MIN_ANSWERS}+ answers; {SETS} sets need {need}")
    # one lighter question a set; the other four from the nuclear pools in proportion, trimming the biggest if spare
    sets_left = SETS - len(PINNED)
    take = [len(pl) for pl in pools]
    take[1] = min(take[1], sets_left)
    if take[0] + take[2] + take[3] < need - take[1]:
        raise ValueError(f"not enough nuclear questions: {take[0] + take[2] + take[3]} for {need - take[1]}")
    while sum(take) > need:
        big = max((0, 2, 3), key=lambda i: take[i])
        take[big] -= 1
    # place item j of a pool of size k at (j + 0.5) / k along the line, then cut the line into fives
    line = sorted(((j + 0.5) / k, pi, j) for pi, k in enumerate(take) for j in range(k))
    chunks = [[pools[pi][j] for _, pi, j in line[i:i + 5]] for i in range(0, need, 5)]

    def clash(ch):
        t = [q["topic"] for q in ch if q["kind"] == "text"]
        return len(t) != len(set(t))
    def swap_out(ch):                                   # swap one clashing question with one from another set
        for q in [q for q in ch if q["kind"] == "text"]:
            for other in chunks:
                if other is ch or any(other is f for f in fixed):
                    continue
                for r in [r for r in other if r["kind"] == "text" and r.get("theme") == q.get("theme")]:
                    ch[ch.index(q)], other[other.index(r)] = r, q
                    if not clash(ch) and not clash(other):
                        return True
                    ch[ch.index(r)], other[other.index(q)] = q, r
        return False
    chunks = [list(ps) for ps in pinned] + chunks
    fixed = [ch for ch in chunks[:len(pinned)]]
    for _ in range(5):                                  # until no set repeats a topic
        for ch in chunks[len(pinned):]:
            if clash(ch):
                swap_out(ch)
    if any(clash(ch) for ch in chunks):
        raise ValueError("couldn't give every set five different topics; add questions on new topics")

    index = {id(p): i for i, p in enumerate(allq)}
    sets = []
    for n, ch in enumerate(chunks):                     # written first, then alternate with the rest
        if n < len(pinned):                             # pinned sets keep their order
            sets.append([index[id(q)] for q in ch])
            continue
        w = [q for q in ch if q["kind"] == "text"]
        o = [q for q in ch if q["kind"] != "text"]
        order = []
        while w or o:
            if w:
                order.append(w.pop(0))
            if o:
                order.append(o.pop(0))
        sets.append([index[id(q)] for q in order])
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
