"""Exports the engravings of brand.py for the website. Run only when a drawing changes:

    cd src/brand && python export.py      (needs what brand.py needs: numpy, opencv-python, pillow, cairocffi, gcc)

Writes to /assets/art/ one SVG per drawing (ink and accent strokes, in the order they are cut), the paper
and grain textures, and the favicons in the repo root. The site draws the SVGs stroke by stroke."""
import json, sys
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageDraw
from brand import *
ROOT = Path(__file__).resolve().parents[2]; ART = ROOT / "assets" / "art"; ART.mkdir(parents=True, exist_ok=True)

F = lambda x: 800 - 590 * np.exp(-(((x - 1545) / 125) ** 2) / 2)
CURVE = np.linspace(1235, 1855, 621)
def bar(k):
    """One bar under the bell. Its top is a piece of the curve and its foot is flat, so it meets both without gaps or overshoot.
    k = 0 is the mean, exactly on the peak (random_ in brand.py stands 10 units to its left)."""
    w = 7.5 if abs(k) < 9 else 4.5; x = 1545 + 28 * k; t = np.linspace(x - w, x + w, 13)
    return np.vstack([np.c_[t, F(t)], [(x + w, 806), (x - w, 806)]])
def bell_ink(c):
    for k in range(-10, 11):
        if k: c.poly(bar(k))
    c.line(np.c_[CURVE, F(CURVE)], 11); c.line([(1225, 806), (1865, 806)], 11)
def bell(c):
    c.poly(bar(0), red=True); bell_ink(c)      # the outline goes over the mean, so the joints are exact

DRAW = dict(bell=bell, ellipse=ellipse, attention=attention, heap=heap, bayes=bayes, overfit=overfit, diffusion=diffusion,
    neurons=neurons, descent=descent, clusters=clusters, margin=margin, convolve=convolve, vectors=vectors, tokens=tokens,
    maze=maze, recursion=recursion, graph=graph, cube=cube, sorting=sorting, stack=stack, target=target, hourglass=hourglass,
    stairs=stairs, dag=dag, confusion=confusion, spiral=spiral, residual=residual, waves=waves, sun=sun, hexes=hexes)

def rdp(P, e=.06):
    if len(P) < 3: return P
    a, b = P[0], P[-1]; d = b - a; L = np.hypot(*d)
    r = P - a
    h = np.hypot(*r.T) if L < 1e-9 else np.abs(d[0] * r[:, 1] - d[1] * r[:, 0]) / L
    i = int(np.argmax(h))
    if h[i] <= e: return np.array([a, b])
    return np.vstack([rdp(P[:i + 1], e)[:-1], rdp(P[i:], e)])
n1 = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")
def shape(P, closed):
    """A path, or a circle when the points are one."""
    m = (P.max(0) + P.min(0)) / 2; r = np.hypot(*(P - m).T)
    if len(P) > 60 and r.std() < .3 and np.hypot(*(P[0] - P[-1])) < 6: return "circle", f'cx="{n1(m[0])}" cy="{n1(m[1])}" r="{n1(r.mean())}"'
    return "path", 'd="M' + "L".join(f"{n1(x)} {n1(y)}" for x, y in rdp(P)) + ("Z" if closed else "") + '"'

for name, art in DRAW.items():
    t = Tape(); art(t)
    kinds = [r for _, r, _ in t.ops]
    for i in range(len(kinds) - 1, -1, -1):
        if kinds[i] is None: kinds[i] = kinds[i + 1] if i + 1 < len(kinds) else False
    lo, hi, body = np.array([9e9, 9e9]), -np.array([9e9, 9e9]), []
    total = {k: max(kinds.count(k), 1) for k in (False, True)}; seen = {False: 0, True: 0}
    for (op, _, a), red in zip(t.ops, kinds):
        P = a["P"] if "P" in a else np.array([[a["x"] - a["r"], a["y"] - a["r"]], [a["x"] + a["r"], a["y"] + a["r"]]])
        w = a.get("w", 0) / 2; lo, hi = np.minimum(lo, P.min(0) - w), np.maximum(hi, P.max(0) + w)
        k = "a" if red else "i"; q = seen[red] / total[red]; seen[red] += 1; st = f'style="--q:{q:.3f}"'
        if op == "line":
            tag, g = shape(P, False)
            dash = f' stroke-dasharray="{" ".join(map(str, a["dash"]))}"' if a["dash"] else ' pathLength="1"'
            body.append(f'<{tag} class="{k} {"g" if a["dash"] else "s"}" {st} stroke-width="{n1(a["w"])}"{dash} {g}/>')
        elif op == "poly": tag, g = shape(P, True); body.append(f'<{tag} class="{k} f{" up" if name == "bell" else ""}" {st} {g}/>')
        elif op == "knock": tag, g = shape(P, True); body.append(f'<{tag} class="{k} k" {st} {g}/>')
        else: body.append(f'<circle class="{k} f" {st} cx="{n1(a["x"])}" cy="{n1(a["y"])}" r="{n1(a["r"])}"/>')
    lo -= 6; hi += 6; x, y = lo; w, h = hi - lo
    css = ".i{stroke:#EEF4FA}.a{stroke:#FF7A30}.s,.g{fill:none;stroke-linecap:round;stroke-linejoin:round}.f{stroke:none}.i.f{fill:#EEF4FA}.a.f{fill:#FF7A30}.k{fill:#122C4E;stroke:none}"
    (ART / f"{name}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{n1(x)} {n1(y)} {n1(w)} {n1(h)}" width="{n1(w)}" height="{n1(h)}"><style>{css}</style>' + "".join(body) + "</svg>")

# paper (background) and grain (tiny gaps in the ink)
g = cv2.resize(ground("BlueOrange"), (1920, 1080), interpolation=cv2.INTER_AREA)
Image.fromarray(g).save(ART / "paper.webp", quality=93, method=6)
a = GRAIN[:480, :480]; Image.fromarray(np.dstack([np.zeros((480, 480, 3), "u1"), a])).save(ART / "grain.webp", quality=60, alpha_quality=60, method=6)

# favicons: the whole bell, centred, clear of the edges
G, I, A = [np.array(v, "f4") for v in PAL["BlueOrange"]]; gr = GRAIN.astype("f4") / 255
c = Plate(); draw(c, bell, 960, 522)
m0 = Plate(); draw(m0, bell_ink, 960, 522); c.ink[:] = m0.ink      # ink printed over the accent
x = (c.ink / 255 * gr)[..., None]; y = (c.acc / 255 * gr)[..., None]; img = (G * (1 - y) + A * y) * (1 - x) + I * x
x0, y0, x1, y1 = [round(v * S) for v in (550, 130, 1370, 950)]
big = Image.fromarray(cv2.resize(img[y0:y1, x0:x1].clip(0, 255).astype("u1"), (512, 512), interpolation=cv2.INTER_AREA))
m = Image.new("L", (2048, 2048), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, 2047, 2047], 384, fill=255)
icon = big.convert("RGBA"); icon.putalpha(m.resize((512, 512), Image.LANCZOS))
icon.resize((192, 192), Image.LANCZOS).save(ROOT / "favicon.png"); icon.save(ROOT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
big.resize((180, 180), Image.LANCZOS).save(ROOT / "apple-touch-icon.png")
print(len(DRAW), "drawings,", sum(f.stat().st_size for f in ART.glob("*.svg")) // 1024, "KB")
