"""Exports the drawing of each project, article and page to /assets/art/NAME.svg, from the drawing engine of the
YouTube channel (Code/engine, not in this repo):

    python src/brand/topics.py "C:/Users/juanp/Proyectos/YouTube/Code/engine"

To change a drawing, change its line in TOPICS (the names are those of engine/objects.py) and run it again."""
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import numpy as np
import brand, objects, finish
from objects import motif, brand_even_shape, brand_node, arc, picture_of, axes
ART = Path(__file__).resolve().parents[2] / "assets" / "art"

@motif
def crossover(g, a, r):
    """Exact records in the LoRA benchmark at 100, 500 and 2,000 labeled examples (log scale): prompted large model, fine-tuned small one."""
    axes(g)
    X = -240 + 490 * np.log([1, 5, 20]) / np.log(20); Y = lambda v: 215 - (np.array(v) - .319) / (.66 - .319) * 470
    P, Q = np.c_[X, Y([.553, .64, .66])], np.c_[X, Y([.319, .513, .637])]
    g.L(P, 10); g.L(Q, 20, True)
    for p in P: g.D(*p, 14, False)
    for q in Q: g.D(*q, 20)

@motif
def flask(g, a, r):
    """An experiment: a flask, its liquid and the bubbles."""
    neck, wide, top, sh, base, lev = 62, 232, -300, -95, 300, 95
    side = lambda y: neck + (wide - neck) * (y - sh) / (base - sh)
    a, b, c = np.array([(side(base - 52), base - 52), (side(base), base), (side(base) - 58, base)]); u = np.linspace(0, 1, 14)[:, None]
    foot = [tuple(q) for q in (1 - u) ** 2 * a + 2 * u * (1 - u) * b + u * u * c]
    both = lambda H: np.array(H + [(-x, y) for x, y in H[::-1]])
    objects.brand_even_hatch(g, both([(neck, sh - 40), (neck, sh), (side(lev), lev)]), 26, 0)
    g.F(both([(side(lev), lev)] + foot), True)
    g.L(np.vstack([both([(neck, top + 34), (neck, sh)] + foot), [(neck, top + 34)]]), 11)
    brand_even_shape(g, [(-neck - 34, top), (neck + 34, top), (neck + 34, top + 36), (-neck - 34, top + 36)], 0)
    for x, y, q in ((-62, 215, 25), (58, 172, 18), (18, 246, 13)): g.K(arc(x, y, q, 0, 360)); g.O(x, y, q, 0, w=9)

TOPICS = dict(
    # projects, and the articles about them
    agents="cycle:4@lens", stages="funnel:4", shielded="shield@bug", crossover="crossover", dashboard="window:dash", chats="speech:3",
    # articles
    helm="wheel", loop="recycle:3", steps="dag", infected="doc@bug", hybrid="join:in", cache="cells:lower,6", schema="braces:rows@lock",
    longorrag="docs:3@lens", search="lens:docs,3", tools="cycle:3@wrench", arcs="arcs", net="neurons", fan="fan", request="globe",
    lowrank="mats:low", noise="noise", plug="plug", btree="tree:2,3,path,box", ship="ship", measure="ruler@check", puzzle="puzzle",
    dominoes="dominoes:5", halving="array:8,one", sand="sand:.4", causes="hbars:6", flask="flask", journal="book@check", code="window:code", trophy="trophy", choice="fork:2@check",
    # pages
    gears="rack:3,3,gear,4", book="book", cv="doc:1@person", person="person@gear", calendar="calendar", compass="compass")

f = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")
INK, ACC, GROUND = "#EEF4FA", "#FF7A30", "#122C4E"

def path(P, closed=False):
    P = np.asarray(P, float); m = (P.max(0) + P.min(0)) / 2; r = np.hypot(*(P - m).T)
    if len(P) > 30 and r.std() < .4 and np.hypot(*(P[0] - P[-1])) < 12: return "circle", f'cx="{f(m[0])}" cy="{f(m[1])}" r="{f(r.mean())}"'
    if len(P) > 4:                                    # leave out points that change nothing
        keep = [0]
        for i in range(1, len(P) - 1):
            a, b = P[keep[-1]], P[i + 1]; d = b - a; l = np.hypot(*d)
            Q = P[keep[-1] + 1:i + 1]
            if l < 1e-6 or np.abs(d[0] * (Q - a)[:, 1] - d[1] * (Q - a)[:, 0]).max() / l > .12: keep.append(i)
        P = P[keep + [len(P) - 1]]
    shut = closed or np.hypot(*(P[0] - P[-1])) < 1 and len(P) > 2
    if shut and not closed: P = P[:-1]
    return "path", 'd="M' + "L".join(f"{f(x)} {f(y)}" for x, y in P) + ("Z" if shut else "") + '"'

class Svg:
    """Stands in for the plate: writes what finish.paint prints as strokes in the order they are cut."""
    def __init__(s, name): s.name, s.out, s.clips = name, [], []
    def add(s, red, kind, body): s.out.append((red, kind, body))
    def knock(s, P): t, g = path(P, True); s.add(None, "k", f"<{t} class=\"@ k\" % {g}/>")
    def fillpath(s, Ps, red):
        if len(Ps) == 1: t, g = path(Ps[0], True)
        else: t, g = "path", 'd="' + "".join(path(P, True)[1][3:-1] for P in Ps) + '"'
        s.add(red, "f", f'<{t} class="@ f" % {g}/>')
    def disc(s, x, y, r, red): s.add(red, "f", f'<circle class="@ f" % cx="{f(x)}" cy="{f(y)}" r="{f(r)}"/>')
    def stroke(s, P, w, red, caps, planes, dash, al=1.0):
        P = np.asarray(P, float); cut = ""; shut = len(P) > 2 and np.hypot(*(P[0] - P[-1])) < 1
        if planes:                                    # the half plane beyond which the line may not show, one clip inside the other
            ref = None
            for p, n in planes:
                t = np.array([-n[1], n[0]]); F = 1500; q = [p - t * F, p + t * F, p + t * F + n * F, p - t * F + n * F]
                i = f"{s.name}{len(s.clips)}"
                s.clips.append(f'<clipPath id="{i}"{f" clip-path=\"url(#{ref})\"" if ref else ""}><path d="M' + "L".join(f"{f(x)} {f(y)}" for x, y in q) + 'Z"/></clipPath>'); ref = i
            cut = f' clip-path="url(#{ref})"'
        t, g = path(P); style = f' stroke-dasharray="{" ".join(f(v) for v in dash)}"' if dash else ' pathLength="1"'
        s.add(red, "s", f'<{t} class="@ {"g" if dash else "s"}{"" if dash or shut or all(caps) else " b"}" % stroke-width="{f(w)}"{style}{cut} {g}/>')
        if not dash and not shut and any(caps) and not all(caps):
            e = P[0] if caps[0] else P[-1]; s.disc(e[0], e[1], w / 2, red)

CSS = f".i{{stroke:{INK}}}.a{{stroke:{ACC}}}.s,.g{{fill:none;stroke-linecap:round;stroke-linejoin:round}}.b{{stroke-linecap:butt}}.f{{stroke:none}}.i.f{{fill:{INK}}}.a.f{{fill:{ACC}}}.k{{fill:{GROUND};stroke:none}}"
only = sys.argv[2:]
for name, spec in TOPICS.items():
    if only and name not in only: continue
    ops = picture_of(spec, 1, 500, 500, 700, 700); s = Svg(name); finish.paint(s, ops)
    kinds = [r for r, _, _ in s.out]
    for i in range(len(kinds) - 1, -1, -1):
        if kinds[i] is None: kinds[i] = kinds[i + 1] if i + 1 < len(kinds) else False
    tot = {k: max(kinds.count(k), 1) for k in (False, True)}; seen = {False: 0, True: 0}; body = ""
    for (_, _, b), r in zip(s.out, kinds):
        r = bool(r); q = seen[r] / tot[r]; seen[r] += 1; body += b.replace("@", "a" if r else "i", 1).replace("%", f'style="--q:{q:.3f}"', 1)
    x0, y0, x1, y1 = finish.bbox(ops); x0, y0, x1, y1 = x0 - 6, y0 - 6, x1 + 6, y1 + 6
    size = f'viewBox="{f(x0)} {f(y0)} {f(x1 - x0)} {f(y1 - y0)}" width="{f(x1 - x0)}" height="{f(y1 - y0)}"'
    (ART / f"{name}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" {size}><style>{CSS}</style>' + (f'<defs>{"".join(s.clips)}</defs>' if s.clips else "") + body + "</svg>")
print(len(TOPICS), "drawings,", sum((ART / f"{n}.svg").stat().st_size for n in TOPICS) // 1024, "KB")
