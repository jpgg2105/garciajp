"""Brand kit: palettes, paper, type, engraving, 30 drawings, thumbnails, banner, animation.
Everything is laid out on a 1920 x 1080 canvas and drawn at 2560 x 1440."""
import ctypes, hashlib, os, subprocess, sys
import cairocffi as cairo
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

S = 4 / 3              # canvas units -> pixels
W, H = 2560, 1440
CX, CY = 1545, 490     # centre of every drawing on the canvas

# ---------------------------------------------------------------- 1. palettes
# name: (ground, ink, accent)
PAL = {
    "BlueOrange":  ((18, 44, 78),    (238, 244, 250), (255, 122, 48)),
    "CobaltGold":  ((26, 68, 184),   (255, 255, 255), (255, 198, 44)),
    "OrangeBlue":  ((240, 116, 44),  (14, 32, 62),    (255, 255, 255)),
    "OxbloodPink": ((92, 18, 36),    (252, 232, 234), (255, 146, 160)),
    "SkyOrange":   ((166, 207, 232), (14, 32, 62),    (228, 78, 18)),
    "GreenGold":   ((18, 62, 48),    (226, 242, 232), (247, 188, 62)),
    "CreamCobalt": ((236, 226, 204), (16, 34, 74),    (28, 88, 214)),
    "OchreCobalt": ((232, 172, 48),  (16, 30, 66),    (20, 78, 190)),
}
light_ink = lambda pal: sum(PAL[pal][1]) > sum(PAL[pal][0])   # light lines on a dark ground?

# ---------------------------------------------------------------- 2. paper and ink texture
_rng = np.random.default_rng(56)

def _noise(s):
    r = max(int(s / 3), 1)
    a = cv2.GaussianBlur(_rng.standard_normal((H // r + 4, W // r + 4)).astype("f4"), (0, 0), s / r)
    return cv2.resize(a / a.std(), (W, H), interpolation=cv2.INTER_CUBIC)

def _paper():
    """Light, slow unevenness + 1,000 fibres + a very soft vignette, as a multiplier near 1."""
    pf = 1 + .010 * _noise(1.2) + .005 * _noise(4) + .010 * _noise(600)
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    for _ in range(1000):
        x, y = _rng.uniform(0, W), _rng.uniform(0, H)
        a = _rng.uniform(0, 6.3)
        p = [(x, y)]
        for _ in range(7):
            a += _rng.normal(0, .35)
            x += np.cos(a) * 6
            y += np.sin(a) * 6
            p.append((x, y))
        d.line(p, fill=int(_rng.uniform(30, 110)), width=1)
    gy, gx = np.mgrid[0:H, 0:W].astype("f4")
    vignette = 1 - .055 * (((gx / W - .45) / .7) ** 2 + ((gy / H - .42) / .7) ** 2)
    fibres = 1 - .06 * cv2.GaussianBlur(np.asarray(im, "f4") / 255, (0, 0), .6)
    return pf * fibres * vignette

PAPER = _paper().astype("f4")
GRAIN = (np.clip(1 - .06 * np.clip(_noise(1.1), 0, 3) - .015 * _noise(9), .6, 1) * 255).astype("u1")
_ground = {}

def ground(pal):
    if pal not in _ground:
        _ground[pal] = np.ascontiguousarray(
            np.clip(np.array(PAL[pal][0], "f4") * PAPER[..., None], 0, 255).astype("u1"))
    return _ground[pal]

# ---------------------------------------------------------------- 3. type
FONTS = dict(
    word="fonts/im-fell-double-pica-latin-400-normal.ttf",     # the word, the label, headings
    number="fonts/im-fell-double-pica-latin-400-italic.ttf",   # the lesson number
    text="fonts/im-fell-dw-pica-latin-400-normal.ttf",         # sentences inside a video
    note="fonts/im-fell-dw-pica-latin-400-italic.ttf",         # small notes beside a drawing
    chapter="fonts/im-fell-dw-pica-sc-latin-400-normal.ttf",   # chapter headings, small capitals
    code="fonts/courier-prime-latin-400-normal.ttf",
    codebold="fonts/courier-prime-latin-700-normal.ttf")
_font, _mask = {}, {}

def text_mask(t, face, size):
    k = (t, face, size)
    if k not in _mask:
        fk = (face, round(size * S))
        f = _font.setdefault(fk, None) or ImageFont.truetype(FONTS[face], fk[1])
        _font[fk] = f
        w, h = int(f.getlength(t)) + int(size * S), int(size * S * 1.7)
        im = Image.new("L", (w, h), 0)
        ImageDraw.Draw(im).text((int(size * S * .3), int(h * .68)), t, font=f, fill=255, anchor="ls")
        _mask[k] = (np.asarray(im), f.getlength(t) / S)
    return _mask[k]

width = lambda t, size, face="word": text_mask(t, face, size)[1]

TEX = (r"\documentclass[10pt]{article}\usepackage{amsmath,amssymb,bm,xcolor}\usepackage{mathpazo}"
       r"\usepackage[active,tightpage]{preview}\definecolor{red}{rgb}{1,0,0}"
       r"\newcommand{\R}[1]{\textcolor{red}{#1}}\newcommand{\m}[1]{\begin{bmatrix}#1\end{bmatrix}}"
       r"\setlength\PreviewBorder{1pt}\begin{document}\begin{preview}$\displaystyle ")

def tex_mask(src, size):
    """Real LaTeX in Palatino. Wrap a term in \\R{...} to print it in the accent colour."""
    k = "tex" + hashlib.md5((src + str(size)).encode()).hexdigest()
    if k not in _mask:
        q = f"/tmp/{k}"
        open(q + ".tex", "w").write(TEX + src + r"$\end{preview}\end{document}")
        subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error",
                        "-output-directory=/tmp", q + ".tex"], check=True, capture_output=True)
        subprocess.run(["pdftoppm", "-r", str(size * S * 7.2), "-png", "-singlefile", q + ".pdf", q], check=True)
        a = np.asarray(Image.open(q + ".png").convert("RGB")).astype(int)
        _mask[k] = ((255 - a[..., 0]).astype("u1"), np.clip(a[..., 0] - a[..., 1], 0, 255).astype("u1"))
    return _mask[k]

# ---------------------------------------------------------------- 4. the plate: one ink layer, one accent layer
def ease(x):
    x = min(max(x, 0.), 1.)
    return x * x * (3 - 2 * x)

class Plate:
    """Draw in ink, or in the accent with red=True. Colour is applied only when it is printed."""
    def __init__(s):
        st = cairo.ImageSurface(cairo.FORMAT_A8, W, H).get_stride()
        s._b = [bytearray(st * H), bytearray(st * H)]
        s.ctx = [cairo.Context(cairo.ImageSurface.create_for_data(b, cairo.FORMAT_A8, W, H, st)) for b in s._b]
        s.ink, s.acc = [np.frombuffer(b, "u1").reshape(H, st)[:, :W] for b in s._b]
        for c in s.ctx:
            c.scale(S, S)
            c.set_line_cap(1)      # round ends
            c.set_line_join(1)     # round corners

    def clear(s):
        s.ink[:] = 0
        s.acc[:] = 0

    def line(s, P, w=2., p=1., red=False, al=1., dash=None, flat=False, clip=None):
        """A stroke; p from 0 to 1 draws it along its own length. flat: square ends and true corners, for an end that
        meets another line. clip: polygons (even-odd) that cut the stroke, for an end that takes the shape of a curve."""
        if p <= 0:
            return
        c, P = s.ctx[bool(red)], np.asarray(P, float)
        if p < 1:
            d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
            j = max(int(np.searchsorted(d, d[-1] * p)), 1)
            u = (d[-1] * p - d[j - 1]) / max(d[j] - d[j - 1], 1e-9)
            P = np.vstack([P[:j], P[j - 1] + (P[j] - P[j - 1]) * u])
        c.set_source_rgba(0, 0, 0, al)
        c.set_line_width(w)
        c.set_dash(dash or [])
        c.save()
        if clip is not None:
            for K in clip:
                c.move_to(*K[0])
                for q in K[1:]:
                    c.line_to(*q)
                c.close_path()
            c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            c.clip()
        if flat:
            c.set_line_cap(0)
            c.set_line_join(0)
            c.set_miter_limit(4)
        c.move_to(*P[0])
        for q in P[1:]:
            c.line_to(*q)
        c.stroke()
        c.restore()
        c.set_dash([])

    def poly(s, P, red=False, al=1.):
        c = s.ctx[bool(red)]
        c.set_source_rgba(0, 0, 0, al)
        c.move_to(*P[0])
        for q in P[1:]:
            c.line_to(*q)
        c.close_path()
        c.fill()

    def dot(s, x, y, r=6, red=True):
        c = s.ctx[bool(red)]
        c.set_source_rgba(0, 0, 0, 1)
        c.arc(x, y, r, 0, 6.3)
        c.fill()

    def knock(s, P):
        """Clear a shape in both layers, so what comes next sits in front with a clean edge."""
        for c in s.ctx:
            c.save()
            c.set_operator(cairo.OPERATOR_DEST_OUT)
            c.set_source_rgba(0, 0, 0, .92)
            c.move_to(*P[0])
            for q in P[1:]:
                c.line_to(*q)
            c.close_path()
            c.fill()
            c.restore()

    def _blit(s, layer, m, x, y, p=1.):
        if p <= 0:
            return
        x, y = int(round(x)), int(round(y))
        h, w = m.shape
        if p < 1:                  # wiped on from the left, with a soft 24 px edge
            m = (m * np.clip((p * (w + 24) - np.arange(w)) / 24, 0, 1)[None]).astype("u1")
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
        if x1 > x0 and y1 > y0:
            d = layer[y0:y1, x0:x1]
            np.maximum(d, m[y0 - y:y1 - y, x0 - x:x1 - x], out=d)

    def text(s, x, y, t, size, face="word", p=1., align="l", red=False):
        m, w = text_mask(t, face, size)
        x -= {"l": 0, "c": w / 2, "r": w}[align]
        s._blit(s.acc if red else s.ink, m, (x - size * .3) * S, y * S - m.shape[0] * .68, p)
        return w

    def tex(s, x, y, src, size=46, p=1., align="l"):
        i, r = tex_mask(src, size)
        X = x * S - {"l": 0, "c": i.shape[1] / 2, "r": i.shape[1]}[align]
        s._blit(s.ink, i, X, y * S - i.shape[0] / 2, p)
        s._blit(s.acc, r, X, y * S - i.shape[0] / 2, p)
        return i.shape[1] / S

    def image(s, A, box, pal):
        """Print a grey picture (0 black .. 1 white) in ink. On a dark ground the ink is the light."""
        x0, y0, x1, y1 = [int(round(v * S)) for v in box]
        k = np.asarray(A) if light_ink(pal) else 1 - np.asarray(A)
        m = cv2.resize(np.clip(k * .95 * 255, 0, 255).astype("u1"), (x1 - x0, y1 - y0), interpolation=cv2.INTER_CUBIC)
        d = s.ink[y0:y1, x0:x1]
        np.maximum(d, m, out=d)

    def full_stop(s, x, y, size, p=1., small=False):
        """The signature. x = end of the word, y = its baseline. Returns the width it takes."""
        R = size * .075 if small else max(size * .068, 32)
        gap = size * .045 if small else 16
        if p > 0:
            s.dot(x + R + gap, y - R * .8, r=R * p)
        return 2 * R + gap

_C = r'''
static inline float c1(float x){return x<0?0:x>1?1:x;}
void print_(int n,const unsigned char*b,const unsigned char*k,const unsigned char*r,const unsigned char*g,
            const float*I,const float*A,float a,unsigned char*o){
  #pragma omp parallel for
  for(int i=0;i<n;i++){ float t=g[i]/255.f, x=c1(k[i]/255.f*t*a), y=c1(r[i]/255.f*t*a*.98f);
    for(int c=0;c<3;c++){ float v=b[3*i+c]; v=v*(1-x)+I[c]*x; v=v*(1-y)+A[c]*y; o[3*i+c]=v+.5f; } } }'''
_lib = None

def print_plate(c, pal, alpha=1.):
    """Ink and accent on coloured paper. Returns a 2560 x 1440 RGB frame."""
    global _lib
    if _lib is None:
        so = f"/tmp/brand_print_{os.getpid()}.so"
        subprocess.run(["gcc", "-O3", "-ffast-math", "-fopenmp", "-shared", "-fPIC", "-xc", "-", "-o", so],
                       input=_C.encode(), check=True)
        _lib = ctypes.CDLL(so)
    P = lambda a: a.ctypes.data_as(ctypes.c_void_p)
    k, r = np.ascontiguousarray(c.ink), np.ascontiguousarray(c.acc)
    I, A = np.array(PAL[pal][1], "f4"), np.array(PAL[pal][2], "f4")
    o = np.empty((H, W, 3), "u1")
    _lib.print_(W * H, P(ground(pal)), P(k), P(r), P(GRAIN), P(I), P(A), ctypes.c_float(alpha), P(o))
    return o

# ---------------------------------------------------------------- 5. engraving helpers
T = np.linspace(0, 2 * np.pi, 121)
rot = lambda a: np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
A2 = np.array([[3., 0], [4, 5]])                              # the matrix of lesson 56
U = np.array([[1, -3], [3, 1]]) / 10 ** .5
SG = np.array([45 ** .5, 5 ** .5])
pt = lambda o, u, v: (o[0] + v[0] * u, o[1] - v[1] * u)
circle = lambda x, y, r: np.c_[x + r * np.cos(T), y + r * np.sin(T)]

def ring(c, x, y, r, w=9, red=False, kn=False):
    P = np.c_[x + r * np.cos(T), y + r * np.sin(T)]
    if kn:
        c.knock(P)
    c.line(P, w, red=red)


def hatch(c, x, y, r, a=0, gap=22, w=(4, 8), clip=None):
    """Parallel lines inside a circle: evenly spaced, the same margin on both sides, cut by the circle itself.
    Draw the ring after it, so the ends lie under the outline."""
    d = np.array([np.cos(a), np.sin(a)])
    n = np.array([-d[1], d[0]])
    m = max(round(2 * r / gap), 2)
    clip = clip or [circle(x, y, r)]
    for i in range(1, m):
        u = r * (2 * i / m - 1)
        h = (r * r - u * u) ** 0.5 + 8
        p = np.array([x, y]) + n * u
        c.line([p - d * h, p + d * h], w[0] + (w[1] - w[0]) * i / m, flat=True, clip=clip)


FAR = np.array([(0, -900), (3000, -900), (3000, 2000), (0, 2000)], float)
outside = lambda *P: [FAR, *P]                                # for clip: everything but these shapes


def loop(c, Q, w, red=False, clip=None):
    """A closed outline with true corners. It starts and ends in the middle of a side, never on a corner."""
    Q = np.asarray(Q, float)
    m = (Q[0] + Q[1]) / 2
    d = (Q[1] - Q[0]) / np.hypot(*(Q[1] - Q[0]))
    c.line(np.vstack([[m], Q[1:], Q[:1], [m + d]]), w, red=red, flat=True, clip=clip)


def link(c, p, q, rp, rq, w, red=False):
    """A straight line between two discs of outer radius rp and rq. It ends just under their edge: draw the discs after it."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = (q - p) / np.hypot(*(q - p))
    k = lambda r: (r * r - w * w / 4) ** 0.5 - 2
    c.line([p + d * k(rp), q - d * k(rq)], w, red=red, flat=True)


def dots(c, P, gap, r, clear):
    """A dotted line. Dots that would touch something are left out whole; clear(p) is the room around p."""
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    n = round(s[-1] / gap)
    for u in np.linspace(0, s[-1], n + 1):
        p = np.array([np.interp(u, s, P[:, 0]), np.interp(u, s, P[:, 1])])
        if clear(p) > r + 4:
            c.dot(*p, r=r, red=False)


def seg_dist(p, a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    t = np.clip((p - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
    return np.hypot(*(p - a - (b - a) * t))


def box(c, x0, y0, x1, y1, w=9, h=0, acc=False, lw=5):
    Q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if acc:
        c.poly(Q, True)
    elif h:
        m = round((y1 - y0) / h)
        for i in range(1, m):
            y = y0 + (y1 - y0) * i / m
            c.line([(x0, y), (x1, y)], lw, flat=True)
    loop(c, Q, w, red=acc)

# ---------------------------------------------------------------- 6. the thirty drawings (red=True means "in the accent")
C0 = (1530, 500)



def ellipse(c):
    Z = 440
    M = A2 / SG[0]
    n = 30

    def f(P):
        return np.array(C0) + (np.asarray(P) @ M.T) * [Z, -Z]

    t = np.linspace(0, 2 * np.pi, 361)
    edge = f(np.c_[np.cos(t), np.sin(t)])
    for i in range(1, n):
        y = -1 + 2 * i / n
        x = (1 - y * y) ** 0.5 + 0.06
        c.line([f((-x, y)), f((x, y))], 3 + 5 * ((1 - y) / 2) ** 1.4, flat=True, clip=[edge])
    for i in (0, 1):
        e = U[:, i] * SG[i] / SG[0] * (1 + 0.04 / SG[i] * SG[0])
        c.line([pt(C0, Z, -e), pt(C0, Z, e)], 26, red=True, flat=True, clip=[edge])
    c.line(edge, 10)


def descent(c):
    L = np.array([1.0, 2.6])
    R = rot(np.radians(28))
    t = np.linspace(0, 2 * np.pi, 241)

    def f(P):
        return np.array([1555, 500]) + (np.asarray(P) @ R.T) * [1, -1]

    for j in range(7):
        c.line(f(np.c_[np.cos(t), np.sin(t) / L[1] ** 0.5] * (j + 1) / 7 * 318), 5 + j * 1.2)
    p = np.array([-232.0, 128.0])
    p *= 318 / np.hypot(p[0], p[1] * L[1] ** 0.5)             # it starts on the outer contour and ends in the centre
    P = [p]
    for _ in range(16):
        p = p - 0.62 * p * L / 1.0 * np.array([0.45, 1.0])
        P.append(p)
    P[-1] = p * 0
    P = f(np.array(P))
    c.line(P, 20, red=True)
    c.dot(*P[0], r=28)
    c.dot(*P[-1], r=20)


def attention(c):
    xs = np.linspace(1240, 1830, 7)
    y = 640
    q = 5
    w = [0.25, 0.95, 0.2, 0.45, 0.7, 0, 0.3]
    for i in (0, 2, 3, 4, 6, 1):                              # the marked one last: the others run into it
        x = xs[i]
        t = np.linspace(0, np.pi, 90)
        m = (x + xs[q]) / 2
        r = abs(x - xs[q]) / 2
        red = i == 1
        P = np.c_[m + r * np.cos(t), y - 46 - np.sin(t) * r * 1.75]
        c.line(np.vstack([[(m + r, y - 6)], P, [(m - r, y - 6)]]), 30 if red else 5 + w[i] * 16, red=red, flat=True)
    for i, x in enumerate(xs):
        c.line([(x, y), (x, y + 190)], 44, red=i in (1,))


def heap(c):
    N = {1: (1530, 170)}
    for i in range(2, 16):
        d = int(np.log2(i))
        px, py = N[i // 2]
        N[i] = (px + (-1 if i % 2 == 0 else 1) * 320 / 2**d, 170 + d * 205)
    path = [1, 3, 6, 12]
    r = lambda i: [62, 50, 40, 30][int(np.log2(i))]
    for i in range(2, 16):
        if i not in path:
            link(c, N[i // 2], N[i], r(i // 2) + 4.5, r(i) + 4.5, 9)
    for i in path[1:]:
        link(c, N[i // 2], N[i], r(i // 2) + 4.5, r(i) + 4.5, 26, red=True)
    for i, (x, y) in N.items():
        if i in path:
            c.dot(x, y, r=r(i) + 4.5)
        else:
            hatch(c, x, y, r(i), 0, 14, (3, 6))
            ring(c, x, y, r(i))


def bayes(c):
    r = 225
    a, b = (1450, 490), (1640, 490)
    h = np.arccos(95 / r)
    t = np.linspace(-h, h, 60)
    u = np.linspace(h, 2 * np.pi - h, 120)
    for (x, y), s in ((a, 1), (b, -1)):                       # each circle without the lens
        far = np.c_[x + s * r * np.cos(u), y + r * np.sin(u)]
        near = np.c_[x + s * (190 - r * np.cos(t)), y + r * np.sin(t)]
        hatch(c, x, y, r, -0.6 * s, clip=[np.vstack([far, near])])
    L = np.r_[np.c_[a[0] + r * np.cos(t), 490 + r * np.sin(t)], np.c_[b[0] - r * np.cos(t), 490 - r * np.sin(t)]]
    c.poly(L, True)
    ring(c, *a, r, 11)
    ring(c, *b, r, 11)


def random_(c):
    def f(x):
        return 800 - 590 * np.exp(-(((x - 1545) / 125) ** 2) / 2)

    for x in np.arange(1255, 1846, 28):
        c.line([(x, 800), (x, f(x) + 8)], 15 if abs(x - 1545) < 250 else 9, red=abs(x - 1545) < 12)
    x = np.linspace(1235, 1855, 120)
    c.line(np.c_[x, f(x)], 11)
    c.line([(1225, 806), (1865, 806)], 11)


def overfit(c):
    x = np.linspace(1265, 1825, 8)
    n = np.array([20, -105, 95, -85, 110, -70, 95, -30])

    def m(x):
        return 700 - 430 * np.sin((x - 1265) / 560 * 2.2) ** 1

    y = m(x) + n
    X = np.linspace(1265, 1825, 200)
    k = []
    xx = np.r_[2 * x[0] - x[1], x, 2 * x[-1] - x[-2]]
    yy = np.r_[y[0] + 120, y, y[-1] + 120]
    for i in range(1, 8):
        t = np.linspace(0, 1, 24)[:, None]
        P = np.c_[xx, yy]
        p0, p1, p2, p3 = P[i - 1 : i + 3]
        k.append(
            0.5
            * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t**3)
        )
    k = np.vstack(k)
    # the smooth curve runs behind the orange one: one unbroken dotted line, clear only of the points
    dots(c, np.c_[X, m(X)], 25, 5.5, lambda p: np.hypot(x - p[0], y - p[1]).min() - 35)
    c.line(k, 22, red=True)
    for a, b in zip(x, y):
        c.knock(circle(a, b, 30))
        hatch(c, a, b, 30, 0, 12, (4, 6))
        ring(c, a, b, 30, 10)


def clusters(c):
    g = np.random.default_rng(8)
    for (x, y), R, a in (((1390, 290), 165, 0.5), ((1710, 429), 160, -0.5), ((1483, 707.5), 175, 1.4)):
        P = []
        while len(P) < 9:
            q = g.uniform(-R + 40, R - 40, 2)
            if 74 < np.hypot(*q) < R - 40 and all(np.hypot(*(q - p)) > 61 for p in P):
                P.append(q)
        ring(c, x, y, R, 7)
        for q in P:
            hatch(c, x + q[0], y + q[1], 21, a, 10, (3, 5))
            ring(c, x + q[0], y + q[1], 21, 7)
        c.dot(x, y, r=36)


def neurons(c):
    Ls = [
        [(1290, y) for y in (250, 490, 730)],
        [(1540, 490 + k * 340 / 3) for k in (-3, -1, 1, 3)],
        [(1790, y) for y in (350, 630)],
    ]
    pa = [Ls[0][1], Ls[1][1], Ls[2][1]]
    for A, B in zip(Ls, Ls[1:]):
        for a in A:
            for b in B:
                if not (a in pa and b in pa):
                    link(c, a, b, 61, 61, 5)
    for a, b in zip(pa, pa[1:]):
        link(c, a, b, 61, 61, 24, red=True)
    for L in Ls:
        for a in L:
            if a in pa:
                c.dot(*a, r=61)
            else:
                hatch(c, *a, 56, 0, 16, (4, 8))
                ring(c, *a, 56, 10)


def convolve(c):
    s = 100
    x0, y0 = 1250, 190
    for j in range(6):
        for i in range(6):
            x, y = x0 + i * s, y0 + j * s
            v = np.exp(-((i - 2.2) ** 2 + (j - 3) ** 2) / 5)
            n = int(2 + v * 8)
            for k in range(1, n + 1):
                q = y + s * k / (n + 1)
                c.line([(x, q), (x + s, q)], 3 + 3.5 * v, flat=True)
    for k in range(1, 6):
        c.line([(x0, y0 + k * s), (x0 + 6 * s, y0 + k * s)], 5, flat=True)
        c.line([(x0 + k * s, y0), (x0 + k * s, y0 + 6 * s)], 5, flat=True)
    loop(c, [(x0, y0), (x0 + 6 * s, y0), (x0 + 6 * s, y0 + 6 * s), (x0, y0 + 6 * s)], 7)
    a, b = x0 + s, y0 + s
    loop(c, [(a, b), (a + 3 * s, b), (a + 3 * s, b + 3 * s), (a, b + 3 * s)], 28, red=True)


def diffusion(c):
    g = np.random.default_rng(3)
    r = 330
    o = np.array((1550, 490))
    X = -r * 0.44                                             # up to here nothing has moved yet
    kept = []
    rows = (np.arange(27) - 13) * 24.0
    for u in rows:
        h = (r * r - u * u) ** 0.5
        if -h < X - 20:
            c.line([o + (-h, u), o + (X, u)], 10, red=True)
    for u in rows:
        h = (r * r - u * u) ** 0.5
        for x in np.arange(max(X + 24, X + 24 + 40 * np.ceil((-h - X - 24) / 40)), h - 12, 40):
            q = np.clip((x + r * 0.45) / (r * 1.3), 0, 1) ** 1.4
            L = 28 * (1 - 0.3 * q)
            if q > 0.05 and g.random() < q * 0.3:
                continue
            for _ in range(40):                               # moved and turned at random, but never onto another
                p = np.array([x, u]) + g.normal(0, 1, 2) * q * 62
                a = g.normal(0, 1) * q * 1.5
                e = p + np.array([np.cos(a), np.sin(a)]) * L
                S = np.linspace(p, e, 6)
                if max(np.hypot(*p), np.hypot(*e)) > r + 45 or p[0] < X + 22:
                    continue
                if all(np.hypot(*(S[:, None] - K[None]).transpose(2, 0, 1)).min() > 17 for K in kept):
                    kept.append(S)
                    c.line([o + p, o + e], 10)
                    break


def margin(c):
    d = np.array([0.62, -0.785])
    d /= np.hypot(*d)
    n = np.array([-d[1], d[0]])
    o = np.array([1545, 490])
    for u in (-84, -58.3, -35.2, 35.2, 58.3, 84):             # the same clear space between all of them
        c.line([o + n * u - d * 430, o + n * u + d * 430], 9 if abs(u) > 80 else 4)
    c.line([o - d * 440, o + d * 440], 28, red=True)
    for a, b in ((-150, 230), (-165, 20), (-150, -190), (-255, 120), (-270, -80)):
        p = o + n * a + d * b
        c.dot(*p, r=35, red=False)
    for a, b in ((150, 190), (150, -20), (165, -235), (255, 80), (262, -130)):
        p = o + n * a + d * b
        ring(c, *p, 30, 10)


def recursion(c):
    o = np.array([1545, 490])
    th = np.radians(15)
    s = 1 / (np.cos(th) + np.sin(th))                         # so the corners of each square lie on the sides of the one before
    sq = lambda k: np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * 285.0 @ rot(k * th).T * s**k + o
    for k in range(10):
        P, In = sq(k), sq(k + 1)
        if k % 2 == 0:                                        # hatch the four corner triangles
            m = max(10 - k, 4)
            for j in range(4):
                a, b, d = P[j], In[j], In[(j - 1) % 4]
                e = (b - d) / np.hypot(*(b - d)) * 14
                for t in np.arange(1, m) / m:
                    c.line([a + (d - a) * t - e, a + (b - a) * t + e], max(5.5 - 0.4 * k, 3), flat=True, clip=[P])
        if k == 9:
            c.poly(In, True)
    for k in range(10):
        loop(c, sq(k), max(11 - 0.7 * k, 5), clip=[sq(k - 1)] if k else None)


def vectors(c):
    o = np.array([1290, 800])
    V = []
    for a, l in ((82, 560), (68, 640), (33, 520), (17, 600), (6, 430), (49, 700)):
        a = np.radians(a)
        d = np.array([np.cos(a) * 0.92, -np.sin(a)])
        V.append((d / np.hypot(*d), l, l == 700))
    def room(p):
        w = min(seg_dist(p, o, o + d * (l - 40)) - (13 if red else 5.5) for d, l, red in V)
        return min(w, *(seg_dist(p, o + d * (l - 45), o + d * l) - (28 if red else 18) for d, l, red in V))
    for r in (190, 340, 490, 640):
        t = np.linspace(-0.04, np.pi / 2 + 0.04, 200)
        dots(c, np.c_[o[0] + r * np.cos(t) * 0.92, o[1] - r * np.sin(t)], 16, 3, room)
    for d, l, red in V:
        n = np.array([-d[1], d[0]])
        e = o + d * l
        h = 70 if red else 46
        c.line([o + d * 36, e - d * h * 0.8], 26 if red else 11, red=red, flat=True)
        c.poly([e, e - d * h + n * h * 0.48, e - d * h - n * h * 0.48], red)
    c.knock(circle(*o, 38))
    ring(c, *o, 38, 11)


def maze(c):
    n = 7
    s = 88
    x0, y0 = 1545 - n * s / 2, 490 - n * s / 2
    g = np.random.default_rng(21)
    seen = {(0, 0)}
    st = [(0, 0)]
    op = set()
    par = {}
    while st:
        x, y = st[-1]
        nb = [
            (x + a, y + b)
            for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))
            if 0 <= x + a < n and 0 <= y + b < n and (x + a, y + b) not in seen
        ]
        if not nb:
            st.pop()
            continue
        q = nb[g.integers(len(nb))]
        op |= {((x, y), q), (q, (x, y))}
        par[q] = (x, y)
        seen.add(q)
        st.append(q)
    # walls: every straight run is one stroke. It stops in the middle of a wall that goes on, and squares a corner
    up = lambda i, j: 0 < i < n and 0 <= j < n and ((i - 1, j), (i, j)) not in op       # a wall from (i, j) down
    lie = lambda i, j: 0 < j < n and 0 <= i < n and ((i, j - 1), (i, j)) not in op      # a wall from (i, j) right
    def runs(wall, end):
        for i in range(1, n):
            k = 0
            while k < n:
                j = k
                while j < n and wall(i, j):
                    j += 1
                if j > k:
                    yield i, k * s - end(i, k), j * s + end(i, j)
                k = j + 1
    for i, a, b in runs(up, lambda i, j: 0 if j in (0, n) or lie(i, j) or lie(i - 1, j) else 6.5):
        c.line([(x0 + i * s, y0 + a), (x0 + i * s, y0 + b)], 13, flat=True)
    for i, a, b in runs(lambda i, j: lie(j, i), lambda i, j: 0 if j in (0, n) or (up(j, i) and up(j, i - 1)) else 6.5):
        c.line([(x0 + a, y0 + i * s), (x0 + b, y0 + i * s)], 13, flat=True)
    loop(c, [(x0, y0), (x0 + n * s, y0), (x0 + n * s, y0 + n * s), (x0, y0 + n * s)], 15)
    p = [(n - 1, n - 1)]
    while p[-1] != (0, 0):
        p.append(par[p[-1]])
    P = [(x0 + (x + 0.5) * s, y0 + (y + 0.5) * s) for x, y in p]
    c.line(P, 24, red=True, flat=True)
    c.dot(*P[0], r=28)
    c.dot(*P[-1], r=28)


def cube(c):
    n = 3
    s = 108
    ex = np.array([0.75**0.5, 0.5]) * s
    ey = np.array([-(0.75**0.5), 0.5]) * s
    ez = np.array([0, -1]) * s
    o = np.array([1545, 490.0])
    for i in range(n):
        for j in range(n):
            for p, u, v, k, m in ((ex, ex, ey, 3, 4), (ex, ex, ez, 6, 7), (ey, ey, ez, 9, 7)):      # top, left, right
                a = o - u * (i + 1) - v * (j + 1)
                if i or j:
                    for t in np.arange(1, m) / m:
                        c.line([a + v * t, a + v * t + u], k, flat=True)
                else:
                    c.poly([a, a + u, a + u + v, a + v], True)
    for k in range(n):                                        # each line of the grid runs over two faces
        for u, v, w in ((ex, ey, ez), (ey, ex, ez), (ez, ex, ey)):
            if k or u is ez:
                c.line([o - u * k - v * n, o - u * k, o - u * k - w * n], 9, flat=True)
    c.line([o, o - ez * n], 9, flat=True)
    loop(c, [o - (ex * a + ey * b + ez * d) * n for a, b, d in ((1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1), (1, 0, 1))], 9)


def graph(c):
    o = np.array([1545, 490])
    N = [o + 300 * np.array([np.cos(a), np.sin(a)]) for a in np.linspace(0, 2 * np.pi, 10)[:-1] - np.pi / 2]
    E = [(i, (i + 1) % 9) for i in range(9)] + [
        (0, 4),
        (0, 5),
        (1, 5),
        (2, 6),
        (3, 7),
        (8, 3),
        (2, 8),
        (6, 1),
        (4, 7),
    ]
    pa = [7, 3, 8, 2]
    red = [{a, b} for a, b in zip(pa, pa[1:])]
    for a, b in E:
        if {a, b} not in red:
            link(c, N[a], N[b], 59, 59, 6)
    for a, b in zip(pa, pa[1:]):
        link(c, N[a], N[b], 59, 59, 24, red=True)
    for i, p in enumerate(N):
        if i in pa:
            c.dot(*p, r=59)
        else:
            hatch(c, *p, 54, i * 0.7, 15, (4, 7))
            ring(c, *p, 54, 10)


def tokens(c):
    R = [
        [150, 90, 230, 80],
        [70, 260, 120, 100],
        [210, 60, 110, 170],
        [100, 180, 70, 200],
        [240, 130, 180],
        [80, 110, 60, 190, 60],
    ]
    for j, ws in enumerate(R):
        y = 170 + j * 128
        k = (610 - 24 * (len(ws) - 1)) / sum(ws)
        x = 1240
        for i, w in enumerate(ws):
            w *= k
            r = 42
            t1 = np.linspace(np.pi / 2, 3 * np.pi / 2, 40)
            t2 = np.linspace(-np.pi / 2, np.pi / 2, 40)
            rr = min(r, w / 2)
            P = np.vstack(
                [np.c_[x + rr + rr * np.cos(t1), y + r * np.sin(t1)], np.c_[x + w - rr + rr * np.cos(t2), y + r * np.sin(t2)]]
            )
            acc = (j, i) == (2, 3)
            if acc:
                c.poly(P, True)
            elif (i + j) % 2 == 0:
                for u in range(-28, 29, 14):
                    c.line([(x, y + u), (x + w, y + u)], 5, flat=True, clip=[P])
            c.line(np.vstack([P, P[:1]]), 9, red=acc)
            x += w + 24


def sorting(c):
    for i in range(8):
        x = 1250 + i * 76
        box(c, x, 800 - (110 + i * 70), x + 54, 800, 10, 18, i == 5)


def stack(c):
    for i in range(6):
        y = 800 - i * 112
        d = [0, 14, -10, 8, -16, 40][i]
        box(c, 1285 + d, y - 88, 1805 + d, y, 11, 17, i == 5)


def target(c):
    for a in np.linspace(0, 2 * np.pi, 73)[:-1]:
        d = np.array([np.cos(a), np.sin(a)])
        c.line([(CX, CY) + d * 245, (CX, CY) + d * 320], 5, flat=True)
        c.line([(CX, CY) + d * 95, (CX, CY) + d * 170], 4, flat=True)
    for r in (320, 245, 170, 95):
        ring(c, CX, CY, r, 11)
    c.dot(CX, CY, r=44)


def hourglass(c):
    H_ = (310, 210, 110, 0, 110, 210, 310)
    X = [CX + 98 * (i - 3) for i in range(7)]
    for i in range(6):                                        # corner to corner, and straight at the centre of the disc
        a, b = [(X[k] + s * 26, H_[k]) if H_[k] else (X[k] + s * 26, 42) for k, s in ((i, 1), (i + 1, -1))]
        for s in (-1, 1):
            c.line([(a[0], CY + s * a[1]), (b[0], CY + s * b[1])], 5, flat=True)
    for x, h in zip(X, H_):
        if h:
            box(c, x - 26, CY - h, x + 26, CY + h, 10, 20)
        else:
            c.dot(x, CY, r=52)


def stairs(c):
    x0, n, w, h = 1235, 6, 103, 108
    for k in range(n * 5 + 1):                                # five lines to a tread, so every tread is ruled alike
        i = min(k // 5, n - 1)
        c.line([(x0 + k * w / 5, 211 + i * h), (x0 + k * w / 5, 807.5)], 6, flat=True)
    c.line([(x0 - 3, 812), (x0 + n * w + 3, 812)], 11, flat=True)
    P = [(x0 - 3, 200)]
    for i in range(1, n):
        P += [(x0 + i * w, 200 + (i - 1) * h), (x0 + i * w, 200 + i * h)]
    c.line(P + [(x0 + n * w + 3, 200 + (n - 1) * h)], 24, red=True, flat=True)


def dag(c):
    N = [(1545, 190), (1330, 390), (1760, 390), (1545, 560), (1300, 770), (1790, 770)]
    E = [(0, 1), (0, 2), (1, 3), (2, 3), (1, 4), (3, 4), (3, 5), (2, 5)]
    red = {(0, 2), (2, 5)}
    for a, b in E:
        p, q = np.array(N[a], float), np.array(N[b], float)
        d = (q - p) / np.hypot(*(q - p))
        n = np.array([-d[1], d[0]])
        e = q - d * 61                                        # the tip rests on the edge of the circle
        R = (a, b) in red
        h = 64 if R else 44
        c.line([p + d * 56, e - d * h * 0.8], 22 if R else 8, red=R, flat=True)
        c.poly([e, e - d * h + n * h * 0.5, e - d * h - n * h * 0.5], R)
    for i, (x, y) in enumerate(N):
        if i in (0, 2, 5):
            c.dot(x, y, r=61)
        else:
            hatch(c, x, y, 56, 0.5, 16, (4, 7))
            ring(c, x, y, 56, 10)


def confusion(c):
    s = 156
    for i in range(4):
        for j in range(4):
            x, y = CX - 312 + j * s, CY - 312 + i * s
            box(
                c, x + 9.5, y + 9.5, x + s - 9.5, y + s - 9.5, 9, 0 if (i + j) % 3 == 1 else 14 if (i + j) % 2 else 26, i == j
            )


def spiral(c):
    t = np.linspace(0, 5.25 * 2 * np.pi, 900)
    r = 18 + t / t[-1] * 310
    P = np.c_[CX + r * np.cos(t - np.pi / 2), CY + r * np.sin(t - np.pi / 2)]
    k = int(np.searchsorted(t, 4.25 * 2 * np.pi))
    c.line(P[: k + 1], 15)
    d = (P[k + 1] - P[k]) / np.hypot(*(P[k + 1] - P[k]))
    n = np.array([-d[1], d[0]])
    back = np.array([P[k] - n * 20, P[k] + n * 20, P[k] + n * 20 - d * 20, P[k] - n * 20 - d * 20])
    c.line(P[k:], 28, red=True, clip=outside(back))           # square where it takes over from the thin line


def residual(c):
    t = np.linspace(-np.pi / 2, np.pi / 2, 60)
    for a, b in ((398, 742), (226, 570)):
        red = a == 226
        P = np.c_[1655 + 165 * np.cos(t) * (1 if red else 0.62), (a + b) / 2 + (b - a) / 2 * np.sin(t)]
        c.line(np.vstack([[(1640, a)], P, [(1640, b)]]), 26 if red else 9, red=red, flat=True)
    for i in range(4):
        y = 170 + i * 172
        i < 3 and c.line([(1465, y + 112), (1465, y + 172)], 10, flat=True)
        box(c, 1290, y, 1640, y + 112, 11, 18)


def waves(c):
    x = np.linspace(1200, 1890, 220)
    B = np.array([(1225, 0), (1865, 0), (1865, 1000), (1225, 1000)], float)      # all cut on the same two verticals
    for i in range(9):
        c.line(
            np.c_[x, 190 + i * 75 + 44 * np.sin((x - 1230) / 630 * 4 * np.pi + i * 0.55) * (1 - abs(i - 4) * 0.08)],
            26 if i == 1 else 10,
            red=i == 1, flat=True, clip=[B],
        )


def sun(c):
    for i, a in enumerate(np.linspace(0, 2 * np.pi, 37)[:-1] - np.pi / 2):
        l = [330, 230, 280, 330, 250][min(i % 9, 9 - i % 9)]  # the same on both sides of each orange ray
        R = i % 9 == 0
        c.line(
            [(CX + 90 * np.cos(a), CY + 90 * np.sin(a)), (CX + l * np.cos(a), CY + l * np.sin(a))],
            24 if R else 10,
            red=R, clip=outside(circle(CX, CY, 114)),
        )
    hatch(c, CX, CY, 92, 0.6, 18, (4, 8))
    ring(c, CX, CY, 92, 11)


def hexes(c):
    s = 78
    R = 66
    a = np.arange(6) * np.pi / 3 + np.pi / 6
    for q in range(-2, 3):
        for r in range(-2, 3):
            if abs(q + r) > 2:
                continue
            x, y = CX + s * 3**0.5 * (q + r / 2) * 0.98, CY + s * 1.5 * r * 0.98
            P = np.c_[x + R * np.cos(a), y + R * np.sin(a)]
            acc = (q, r) in ((0, -2), (0, -1), (1, -1))
            if acc:
                c.poly(P, True)
            elif (q - r) % 3 != 1:
                for i in range(1, 7):
                    u = R * (2 * i / 7 - 1)
                    c.line([(x - R, y + u), (x + R, y + u)], 5, flat=True, clip=[P])
            loop(c, P, 10, red=acc)

# ---------------------------------------------------------------- 7. which drawing, which word, which colours
F, A, E = "AI Fundamentals", "Advanced AI", "AI Engineering"
# key: (drawing, word, series, lesson number, palette)
LESSONS = {
    "svd":        (ellipse, "SVD", F, 56, "BlueOrange"),
    "attention":  (attention, "Attention", A, 160, "CobaltGold"),
    "heaps":      (heap, "Heaps", E, 287, "OrangeBlue"),
    "bayes":      (bayes, "Bayes", F, 40, "OxbloodPink"),
    "overfit":    (overfit, "Overfit", F, 65, "SkyOrange"),
    "diffusion":  (diffusion, "Diffusion", A, 174, "GreenGold"),
    "neurons":    (neurons, "Neurons", F, 134, "CreamCobalt"),
    "descent":    (descent, "Descent", F, 60, "BlueOrange"),
    "random":     (random_, "Random", F, 30, "GreenGold"),
    "clusters":   (clusters, "Clusters", F, 90, "OchreCobalt"),
    "margin":     (margin, "Margin", F, 72, "CobaltGold"),
    "convolve":   (convolve, "Convolve", F, 146, "SkyOrange"),
    # drawn, but word and palette are still proposals
    "embeddings": (vectors, "Vectors", F, 154, "CobaltGold"),
    "tokens":     (tokens, "Tokens", F, 192, "BlueOrange"),
    "rewards":    (maze, "Rewards", A, 182, "OxbloodPink"),
    "recursion":  (recursion, "Recursion", E, 285, "OchreCobalt"),
    "graphs":     (graph, "Graphs", E, 288, "GreenGold"),
    "tensors":    (cube, "Tensors", F, 57, "OrangeBlue"),
    "sorting":    (sorting, "Sorting", E, 282, "SkyOrange"),
    "stacks":     (stack, "Stacks", E, 284, "CobaltGold"),
    "bottleneck": (hourglass, "Encode", A, 172, "OrangeBlue"),
    "schedule":   (stairs, "Schedule", F, 137, "OchreCobalt"),
    "causes":     (dag, "Causes", F, 49, "CreamCobalt"),
    "metrics":    (confusion, "Recall", F, 79, "GreenGold"),
    "memory":     (spiral, "Memory", F, 155, "OxbloodPink"),
    "residual":   (residual, "ResNet", F, 147, "BlueOrange"),
    "seasons":    (waves, "Seasons", F, 99, "OrangeBlue"),
    "places":     (hexes, "Places", F, 105, "CobaltGold"),
}
SPARE = {"target": target, "sun": sun}      # drawn, not yet given to a lesson
CYCLE = ["BlueOrange", "OxbloodPink", "SkyOrange", "GreenGold", "OrangeBlue", "CobaltGold", "CreamCobalt", "OchreCobalt"]

def palette_for(number):
    """The colours of a lesson: the chosen ones if it has them, otherwise the cycle, never equal to a neighbour."""
    chosen = {n: p for _, _, _, n, p in LESSONS.values()}
    last = None
    for n in range(1, number + 1):
        k = n % len(CYCLE)
        last = chosen.get(n) or next(p for p in CYCLE[k:] + CYCLE[:k] if p not in (last, chosen.get(n + 1)))
    return last

# ---------------------------------------------------------------- 8. placing and animating a drawing
class Tape:
    """Records the strokes of a drawing so they can be replayed little by little."""
    def __init__(s):
        s.ops = []
    def line(s, P, w=2., p=1., red=False, al=1., dash=None, flat=False, clip=None):
        s.ops.append(("line", bool(red), dict(P=np.array(P, float), w=w, al=al, dash=dash, flat=flat, clip=clip)))
    def poly(s, P, red=False, al=1.):
        s.ops.append(("poly", bool(red), dict(P=np.array(P, float), al=al)))
    def dot(s, x, y, r=6, red=True):
        s.ops.append(("dot", bool(red), dict(x=x, y=y, r=r)))
    def knock(s, P):
        s.ops.append(("knock", None, dict(P=np.array(P, float))))

_tapes = {}

def draw(c, art, cx=CX, cy=CY, scale=1., ink=1., accent=1.):
    """Place a drawing. ink and accent run from 0 to 1: the engraving is cut first, the accent comes last."""
    if art not in _tapes:
        t = Tape()
        art(t)
        kinds = [r for _, r, _ in t.ops]
        for i in range(len(kinds) - 1, -1, -1):      # a cleared shape belongs to the stroke after it
            if kinds[i] is None:
                kinds[i] = kinds[i + 1] if i + 1 < len(kinds) else False
        _tapes[art] = (t.ops, kinds)
    ops, kinds = _tapes[art]
    total, seen = {k: max(kinds.count(k), 1) for k in (False, True)}, {False: 0, True: 0}
    for q in c.ctx:
        q.save()
        q.translate(cx, cy)
        q.scale(scale, scale)
        q.translate(-CX, -CY)
    for (name, _, a), red in zip(ops, kinds):
        g, n = (accent if red else ink), total[red]
        overlap = min(n, 6)                          # up to six strokes are being cut at once
        p = min(max(g * (n + overlap - 1) / overlap - seen[red] / overlap, 0), 1)
        seen[red] += 1
        if p <= 0:
            continue
        if name == "line":
            c.line(a["P"], a["w"], p, red, a["al"], a["dash"], a["flat"], a["clip"])
        elif name == "poly":
            c.poly(a["P"], red, a["al"] * p)
        elif name == "dot":
            c.dot(a["x"], a["y"], a["r"] * p, red)
        else:
            c.knock(a["P"])
    for q in c.ctx:
        q.restore()

# ---------------------------------------------------------------- 9. thumbnail, title card, banner, Short cover
def lay_out(c, art, word, series, number, ink=1., accent=1., word_p=1., label_p=1., number_p=1., stop_p=1.):
    draw(c, art, ink=ink, accent=accent)
    size = min(620, 970 / width(word, 100) * 100)
    base = 560 + size * .33
    w = c.text(90, base, word, size, p=word_p)
    c.full_stop(90 + w, base, size, stop_p)
    w = c.text(100, 175, series, 104, p=label_p)
    c.text(100 + w + 38, 175, str(number), 112, "number", p=number_p, red=True)

def thumbnail(key):
    art, word, series, number, pal = LESSONS[key]
    c = Plate()
    lay_out(c, art, word, series, number)
    return cv2.resize(print_plate(c, pal), (1280, 720), interpolation=cv2.INTER_AREA)

def title_card(key, t, c=None):
    """The thumbnail, drawing itself. t in seconds; finished at 3.2, hold until 5."""
    art, word, series, number, pal = LESSONS[key]
    c = c or Plate()
    c.clear()
    at = lambda start, length: ease((t - start) / length)
    lay_out(c, art, word, series, number, ink=at(.3, 1.8), accent=at(2.0, .8), label_p=at(.5, .6),
            word_p=at(1.0, .9), number_p=at(2.3, .4), stop_p=at(2.95, .25))
    return print_plate(c, pal)

BANNER = [[("random", "GreenGold"), ("heaps", "CreamCobalt"), ("recursion", "CobaltGold"), ("descent", "SkyOrange"), ("margin", "OxbloodPink")],
          [("bayes", "OchreCobalt"), ("attention", "OxbloodPink"), ("svd", "BlueOrange"), ("neurons", "OrangeBlue"), ("diffusion", "CobaltGold")],
          [("tensors", "CreamCobalt"), ("embeddings", "CobaltGold"), ("clusters", "SkyOrange"), ("tokens", "OchreCobalt"), ("rewards", "GreenGold")]]

def banner():
    a, first = 420, -90
    o = np.zeros((H, W, 3), "u1")
    px = lambda v, m: int(round(np.clip(v, 0, m) * S))
    for r, row in enumerate(BANNER):
        for k, (key, pal) in enumerate(row):
            x, y = first + a * k, first + a * r
            c = Plate()
            draw(c, LESSONS[key][0], x + a / 2 + {0: 35, 4: -32}.get(k, 0), y + a / 2, .335 if key == "svd" else .375)
            y0, y1, x0, x1 = px(y, 1080), px(y + a, 1080), px(x, 1920), px(x + a, 1920)
            o[y0:y1, x0:x1] = print_plate(c, pal)[y0:y1, x0:x1]
    return o

def short_cover(key):
    """1080 x 1920. The same parts, stacked; the middle 1080 x 1080 also works alone."""
    art, word, series, number, pal = LESSONS[key]
    c = Plate()                                       # a tall page is cut out of the wide plate at half size
    k = .5
    w = c.text(690, 175, series, 104 * k)
    c.text(690 + w + 19, 175, str(number), 112 * k, "number", red=True)
    size = min(310, 440 / width(word, 100) * 100)
    w = c.text(690, 420, word, size)
    c.dot(690 + w + size * .068 + 8, 420 - size * .055, r=size * .068)
    draw(c, art, 960, 690, .66)
    x0, x1 = round(656.25 * S), round(656.25 * S) + round(607.5 * S)
    return cv2.resize(print_plate(c, pal)[:, x0:x1], (1080, 1920), interpolation=cv2.INTER_CUBIC)

# ---------------------------------------------------------------- 10. inside a video: maths that moves
def carried_disc(c, o, unit, M, p=1., n=46):
    """An engraved disc whose ruling is carried along by the matrix M. This is what a matrix looks like here."""
    f = lambda P: np.array(o) + (np.asarray(P) @ M.T) * [unit, -unit]
    for i in range(1, n):
        if i / n > p:
            break
        y = -1 + 2 * i / n
        x = (1 - y * y) ** .5
        c.line([f((-x, y)), f((x, y))], 1.6 + 2.4 * ((1 - y) / 2) ** 1.6, al=.9)
    c.line(f(np.c_[np.cos(T), np.sin(T)]), 5, p)

def scene_matrix(c, t, pal="BlueOrange"):
    """A worked example. Each number is the second at which the voice says the word."""
    say = dict(circle=.6, matrix=2.2, go=3.0, axes=6.8, end=9)
    at = lambda cue, length=.8: ease((t - say[cue]) / length)
    c.clear()
    c.text(100, 130, "One matrix, every direction at once", 58, "text", p=at("circle"))
    M = np.eye(2) + (A2 / 2.3 - np.eye(2)) * at("go", 3.4)       # the change itself, never a cut
    carried_disc(c, (1330, 570), 150, M, at("circle", 1.2))
    c.tex(130, 520, r"A=\m{3&0\\4&5}", 92, p=at("matrix"))
    for i in (0, 1):                                             # the accent waits for the answer
        e = U[:, i] * SG[i] / 2.3
        c.line([pt((1330, 570), 150, -e), pt((1330, 570), 150, e)], 14, at("axes"), red=True)
    fade = min(1, (say["end"] - t) / .4)
    return print_plate(c, pal, max(fade, 0))

def film(frame, seconds, name):
    """15 drawings a second, each held for two frames of a 30 fps file."""
    p = subprocess.Popen(("ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s 2560x1440 -r 15 -i - -r 30 -c:v libx264 "
                          "-crf 18 -preset veryfast -g 60 -vf scale=out_color_matrix=bt709,format=yuv420p "
                          "-colorspace bt709 -color_primaries bt709 -color_trc bt709 tmp_" + name).split(), stdin=subprocess.PIPE)
    for i in range(round(seconds * 15)):
        p.stdin.write(frame(i / 15).tobytes())
    p.stdin.close()
    assert p.wait() == 0
    os.rename("tmp_" + name, name)

if __name__ == "__main__":
    save = lambda im, name: Image.fromarray(im).save(name, quality=94, subsampling=0)
    what = sys.argv[1] if len(sys.argv) > 1 else "thumbs"
    arg = sys.argv[2] if len(sys.argv) > 2 else "svd"
    if what == "thumbs":
        for key in LESSONS:
            save(thumbnail(key), f"{LESSONS[key][3]:03d}_{key}.jpg")
    elif what == "thumb":
        save(thumbnail(arg), f"{LESSONS[arg][3]:03d}_{arg}.jpg")
    elif what == "banner":
        save(banner(), "banner.jpg")
    elif what == "short":
        save(short_cover(arg), f"short_{arg}.jpg")
    elif what == "title":
        plate = Plate()
        film(lambda t: title_card(arg, t, plate), 5, f"title_{arg}.mp4")
    elif what == "scene":
        plate = Plate()
        film(lambda t: scene_matrix(plate, t), 9, "scene_matrix.mp4")