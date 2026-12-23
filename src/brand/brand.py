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

    def line(s, P, w=2., p=1., red=False, al=1., dash=None):
        """A stroke; p from 0 to 1 draws it along its own length."""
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
        c.move_to(*P[0])
        for q in P[1:]:
            c.line_to(*q)
        c.stroke()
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


def hatch(c, x, y, r, a=0, gap=22, w=(4, 8)):
    d = np.array([np.cos(a), np.sin(a)])
    n = np.array([-d[1], d[0]])
    for u in np.arange(-r + gap * 0.8, r - 4, gap):
        h = max(r * r - u * u, 0) ** 0.5
        p = np.array([x, y]) + n * u
        c.line([p - d * h, p + d * h], w[0] + (w[1] - w[0]) * (u + r) / (2 * r))


def box(c, x0, y0, x1, y1, w=9, h=0, acc=False, lw=5):
    Q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if acc:
        c.poly(Q, True)
    elif h:
        for y in np.arange(y0 + h, y1 - 4, h):
            c.line([(x0 + 9, y), (x1 - 9, y)], lw)
    c.line(Q + [Q[0]], w, red=acc)

# ---------------------------------------------------------------- 6. the thirty drawings (red=True means "in the accent")
C0 = (1530, 500)



def ellipse(c):
    Z = 440
    M = A2 / SG[0]
    n = 30

    def f(P):
        return np.array(C0) + (np.asarray(P) @ M.T) * [Z, -Z]

    t = np.linspace(0, 6.2832, 181)
    for i in range(1, n):
        y = -1 + 2 * i / n
        x = (1 - y * y) ** 0.5
        c.line([f((-x, y)), f((x, y))], 3 + 5 * ((1 - y) / 2) ** 1.4)
    c.line(f(np.c_[np.cos(t), np.sin(t)]), 10)
    for i in (0, 1):
        e = U[:, i] * SG[i] / SG[0]
        c.line([pt(C0, Z, -e), pt(C0, Z, e)], 26, red=True)


def descent(c):
    L = np.array([1.0, 2.6])
    R = rot(np.radians(28))
    t = np.linspace(0, 6.2832, 241)

    def f(P):
        return np.array([1555, 500]) + (np.asarray(P) @ R.T) * [1, -1]

    for j, v in enumerate(np.linspace(0.13, 1, 7)):
        c.line(f(np.c_[np.cos(t), np.sin(t) / L[1] ** 0.5] * v * 318), 5 + j * 1.2)
    p = np.array([-232.0, 128.0])
    P = [p]
    for _ in range(16):
        p = p - 0.62 * p * L / 1.0 * np.array([0.45, 1.0])
        P.append(p)
    P = f(np.array(P))
    c.line(P, 20, red=True)
    c.dot(*P[0], r=28)
    c.dot(*P[-1], r=22)


def attention(c):
    xs = np.linspace(1240, 1830, 7)
    y = 640
    q = 5
    w = [0.25, 0.95, 0.2, 0.45, 0.7, 0, 0.3]
    for i, x in enumerate(xs):
        if i != q:
            t = np.linspace(0, np.pi, 90)
            m = (x + xs[q]) / 2
            r = abs(x - xs[q]) / 2
            red = i == 1
            c.line(np.c_[m + r * np.cos(t), y - 46 - np.sin(t) * r * 1.75], 30 if red else 5 + w[i] * 16, red=red)
    for i, x in enumerate(xs):
        c.line([(x, y), (x, y + 190)], 44, red=i in (1,))


def heap(c):
    N = {1: (1530, 170)}
    for i in range(2, 16):
        d = int(np.log2(i))
        px, py = N[i // 2]
        N[i] = (px + (-1 if i % 2 == 0 else 1) * 320 / 2**d, 170 + d * 205)
    path = [1, 3, 6, 12]
    for i in range(2, 16):
        if i not in path:
            c.line([N[i // 2], N[i]], 9)
    c.line([N[i] for i in path], 26, red=True)
    for i, (x, y) in N.items():
        r = [66, 54, 44, 34][int(np.log2(i))]
        t = np.linspace(0, 6.2832, 90)
        c.knock(np.c_[x + r * np.cos(t), y + r * np.sin(t)])
        if i in path:
            c.dot(x, y, r=r)
        else:
            c.line(np.c_[x + r * np.cos(t), y + r * np.sin(t)], 9)
            for u in np.arange(-r + 12, r - 4, 14):
                h = (r * r - u * u) ** 0.5
                c.line([(x - h, y + u), (x + h, y + u)], 3 + 3 * (u + r) / (2 * r))


def bayes(c):
    r = 225
    a, b = (1450, 490), (1640, 490)
    hatch(c, *a, r, -0.6)
    hatch(c, *b, r, 0.6)
    h = np.arccos(95 / r)
    t = np.linspace(-h, h, 60)
    L = np.r_[np.c_[a[0] + r * np.cos(t), 490 + r * np.sin(t)], np.c_[b[0] - r * np.cos(t), 490 - r * np.sin(t)]]
    c.knock(L)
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
    c.line(np.c_[X, m(X)], 10, dash=[2, 24])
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
    c.line(np.vstack(k), 22, red=True)
    for a, b in zip(x, y):
        ring(c, a, b, 30, 10, kn=True)
        hatch(c, a, b, 30, 0, 13, (4, 6))


def clusters(c):
    g = np.random.default_rng(8)
    for (x, y), R, a in (((1390, 290), 165, 0.5), ((1690, 420), 160, -0.5), ((1470, 690), 175, 1.4)):
        P = []
        while len(P) < 9:
            q = g.uniform(-R + 30, R - 30, 2)
            if 62 < np.hypot(*q) < R - 30 and all(np.hypot(*(q - p)) > 58 for p in P):
                P.append(q)
        ring(c, x, y, R, 7)
        for q in P:
            ring(c, x + q[0], y + q[1], 21, 7)
            hatch(c, x + q[0], y + q[1], 21, a, 10, (3, 5))
        c.dot(x, y, r=36)


def neurons(c):
    Ls = [
        [(1290, y) for y in (250, 490, 730)],
        [(1540, y) for y in (150, 376, 604, 830)],
        [(1790, y) for y in (350, 630)],
    ]
    pa = [Ls[0][1], Ls[1][1], Ls[2][1]]
    for A, B in zip(Ls, Ls[1:]):
        for a in A:
            for b in B:
                c.line([a, b], 5)
    c.line(pa, 24, red=True)
    for L in Ls:
        for a in L:
            if a in pa:
                c.knock(np.c_[a[0] + 66 * np.cos(T), a[1] + 66 * np.sin(T)])
                c.dot(*a, r=58)
            else:
                ring(c, *a, 56, 10, kn=True)
                hatch(c, *a, 56, 0, 16, (4, 8))


def convolve(c):
    s = 100
    x0, y0 = 1250, 190
    for j in range(6):
        for i in range(6):
            x, y = x0 + i * s, y0 + j * s
            v = np.exp(-((i - 2.2) ** 2 + (j - 3) ** 2) / 5)
            n = int(2 + v * 8)
            for k in range(n):
                q = y + 8 + (s - 16) * (k + 0.5) / n
                c.line([(x + 10, q), (x + s - 10, q)], 3 + 5 * v)
    for k in range(7):
        c.line([(x0, y0 + k * s), (x0 + 6 * s, y0 + k * s)], 5)
        c.line([(x0 + k * s, y0), (x0 + k * s, y0 + 6 * s)], 5)
    a, b = x0 + s, y0 + s
    c.line([(a, b), (a + 3 * s, b), (a + 3 * s, b + 3 * s), (a, b + 3 * s), (a, b)], 28, red=True)


def diffusion(c):
    g = np.random.default_rng(3)
    r = 330
    o = (1550, 490)
    for u in np.arange(-r + 14, r, 24):
        h = (r * r - u * u) ** 0.5
        xs = np.arange(-h, h, 34)
        for x in xs:
            q = np.clip((x + r * 0.45) / (r * 1.3), 0, 1) ** 1.4
            L = min(34, h - x)
            if g.random() < q * 0.35:
                continue
            p = np.array([o[0] + x, o[1] + u]) + g.normal(0, 1, 2) * q * 62
            a = g.normal(0, 1) * q * 1.5
            c.line([p, p + np.array([np.cos(a), np.sin(a)]) * L * (1 - 0.35 * q)], 10, red=x < -r * 0.42)


def margin(c):
    d = np.array([0.62, -0.785])
    n = np.array([0.785, 0.62])
    o = np.array([1545, 490])
    for u in np.arange(-84, 85, 21):
        if abs(u) > 24:
            c.line([o + n * u - d * 430, o + n * u + d * 430], 9 if abs(u) > 80 else 4)
    c.line([o - d * 440, o + d * 440], 28, red=True)
    for a, b in ((-150, 230), (-165, 20), (-140, -190), (-255, 120), (-270, -80)):
        p = o + n * a + d * b
        c.dot(*p, r=34, red=False)
    for a, b in ((150, 190), (140, -20), (165, -235), (255, 80), (262, -130)):
        p = o + n * a + d * b
        ring(c, *p, 32, 10)


def recursion(c):
    o = np.array([1545, 490])
    q = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * 285.0
    for k in range(11):
        P = q @ rot(k * np.radians(13)).T * (0.80**k) + o
        last = k == 10
        if k == 10:
            c.poly(P, True)
        elif k % 2 == 0 and k < 9:
            In = q @ rot((k + 1) * np.radians(13)).T * (0.80 ** (k + 1)) + o  # hatch the four corner triangles
            for j in range(4):
                a, b, d = P[j], In[j], In[(j - 1) % 4]
                for t in np.linspace(0.15, 0.95, max(9 - k, 3)):
                    c.line([a + (b - a) * t, a + (d - a) * t], max(5.5 - 0.4 * k, 3))
        c.line(np.vstack([P, P[:1]]), max(11 - 0.7 * k, 5), red=False) if not last else None


def vectors(c):
    o = np.array([1290, 800])
    for r in (190, 340, 490, 640):
        t = np.linspace(-0.04, np.pi / 2 + 0.04, 60)
        c.line(np.c_[o[0] + r * np.cos(t) * 0.92, o[1] - r * np.sin(t)], 5, dash=[2, 20])
    for a, l, red in ((82, 560, 0), (68, 640, 0), (49, 700, 1), (33, 520, 0), (17, 600, 0), (6, 430, 0)):
        a = np.radians(a)
        d = np.array([np.cos(a) * 0.92, -np.sin(a)])
        d /= np.hypot(*d)
        n = np.array([-d[1], d[0]])
        e = o + d * l
        w = 26 if red else 11
        h = 70 if red else 46
        c.line([o, e - d * h * 0.8], w, red=bool(red))
        c.poly([e, e - d * h + n * h * 0.48, e - d * h - n * h * 0.48], bool(red))
    c.knock(np.c_[o[0] + 44 * np.cos(T), o[1] + 44 * np.sin(T)])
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
    for y in range(n):
        for x in range(n):
            X, Y = x0 + x * s, y0 + y * s
            if x < n - 1 and ((x, y), (x + 1, y)) not in op:
                c.line([(X + s, Y), (X + s, Y + s)], 13)
            if y < n - 1 and ((x, y), (x, y + 1)) not in op:
                c.line([(X, Y + s), (X + s, Y + s)], 13)
    c.line([(x0, y0), (x0 + n * s, y0), (x0 + n * s, y0 + n * s), (x0, y0 + n * s), (x0, y0)], 15)
    p = [(n - 1, n - 1)]
    while p[-1] != (0, 0):
        p.append(par[p[-1]])
    P = [(x0 + (x + 0.5) * s, y0 + (y + 0.5) * s) for x, y in p]
    c.line(P, 24, red=True)
    c.dot(*P[0], r=32)
    c.dot(*P[-1], r=32)


def cube(c):
    n = 3
    s = 108
    ex = np.array([0.866, 0.5]) * s
    ey = np.array([-0.866, 0.5]) * s
    ez = np.array([0, -1]) * s
    o = np.array([1545, 490.0])

    def face(a, u, v, k, acc, m):
        Q = [a, a + u, a + u + v, a + v]
        if acc:
            c.poly(Q, True)
        else:
            for t in np.linspace(0, 1, m + 2)[1:-1]:
                c.line([a + v * t + u * 0.07, a + v * t + u * 0.93], k)
        c.line(Q + [Q[0]], 9)

    for i in range(n):
        for j in range(n):
            t = o + ez * 0
            face(t - ex * (i + 1) - ey * (j + 1) + 0 * ez, ex, ey, 3, (i, j) == (0, 0), 3)  # top
            face(t - ex * (i + 1) - ez * (j + 1), ex, ez, 6, (i, j) == (0, 0), 6)  # left
            face(t - ey * (i + 1) - ez * (j + 1), ey, ez, 9, (i, j) == (0, 0), 6)  # right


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
    for a, b in E:
        c.line([N[a], N[b]], 6)
    c.line([N[i] for i in pa], 24, red=True)
    for i, p in enumerate(N):
        r = 54
        if i in pa:
            c.knock(np.c_[p[0] + (r + 8) * np.cos(T), p[1] + (r + 8) * np.sin(T)])
            c.dot(*p, r=r)
        else:
            ring(c, *p, r, 10, kn=True)
            hatch(c, *p, r, i * 0.7, 15, (4, 7))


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
            acc = (j, i) in ((2, 3),)
            h = 84
            r = h / 2
            t1 = np.linspace(np.pi / 2, 3 * np.pi / 2, 20)
            t2 = np.linspace(-np.pi / 2, np.pi / 2, 20)
            rr = min(r, w / 2)
            P = np.vstack(
                [
                    np.c_[x + rr + rr * np.cos(t1), y - r * np.sin(t1) * -1],
                    np.c_[x + w - rr + rr * np.cos(t2), y + r * np.sin(t2)],
                ]
            )
            if acc:
                c.poly(P, True)
            elif (i + j) % 2 == 0:
                for u in np.arange(-r + 14, r - 6, 15):
                    h_ = rr * (1 - (u / r) ** 2) ** 0.5
                    c.line([(x + rr - h_, y + u), (x + w - rr + h_, y + u)], 5)
                c.line(np.vstack([P, P[:1]]), 9)
            else:
                c.line(np.vstack([P, P[:1]]), 9)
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
    for r in (320, 245, 170, 95):
        ring(c, CX, CY, r, 11)
    for a in np.linspace(0, 2 * np.pi, 73)[:-1]:
        c.line([(CX + 252 * np.cos(a), CY + 252 * np.sin(a)), (CX + 313 * np.cos(a), CY + 313 * np.sin(a))], 5)
        c.line([(CX + 102 * np.cos(a), CY + 102 * np.sin(a)), (CX + 163 * np.cos(a), CY + 163 * np.sin(a))], 4)
    c.dot(CX, CY, r=44)


def hourglass(c):
    for i, h in enumerate((310, 210, 110, 0, 110, 210, 310)):
        x = 1250 + i * 98
        if h:
            box(c, x - 26, CY - h, x + 26, CY + h, 10, 20)
        else:
            c.dot(x, CY, r=52)
    for i, (a, b) in enumerate(((310, 210), (210, 110), (110, 40), (40, 110), (110, 210), (210, 310))):
        x = 1250 + i * 98
        [c.line([(x + 30, CY + s * a), (x + 68, CY + s * b)], 5) for s in (-1, 1)]


def stairs(c):
    P = [(1235, 200)]
    for i in range(6):
        P += [(1235 + (i + 1) * 103, 200 + i * 108), (1235 + (i + 1) * 103, 200 + (i + 1) * 108)]
    for x in np.arange(1255, 1850, 22):
        i = min(int((x - 1235) // 103), 5)
        c.line([(x, 214 + i * 108), (x, 810)], 6)
    c.line(P[:-1], 24, red=True)
    c.line([(1235, 812), (1855, 812)], 11)


def dag(c):
    N = [(1545, 190), (1330, 390), (1760, 390), (1545, 560), (1300, 770), (1790, 770)]
    E = [(0, 1), (0, 2), (1, 3), (2, 3), (1, 4), (3, 4), (3, 5), (2, 5)]
    red = {(0, 2), (2, 5)}
    for a, b in E:
        p, q = np.array(N[a], float), np.array(N[b], float)
        d = (q - p) / np.hypot(*(q - p))
        n = np.array([-d[1], d[0]])
        e = q - d * 70
        R = (a, b) in red
        c.line([p, e - d * 30], 22 if R else 8, red=R)
        h = 64 if R else 44
        c.poly([e, e - d * h + n * h * 0.5, e - d * h - n * h * 0.5], R)
    for i, (x, y) in enumerate(N):
        if i in (0, 2, 5):
            c.knock(np.c_[x + 66 * np.cos(T), y + 66 * np.sin(T)])
            c.dot(x, y, r=56)
        else:
            ring(c, x, y, 56, 10, kn=True)
            hatch(c, x, y, 56, 0.5, 16, (4, 7))


def confusion(c):
    s = 156
    for i in range(4):
        for j in range(4):
            x, y = CX - 312 + j * s, CY - 312 + i * s
            box(
                c, x + 7, y + 7, x + s - 7, y + s - 7, 9, 0 if (i + j) % 3 == 1 else 14 if (i + j) % 2 else 26, i == j
            )


def spiral(c):
    t = np.linspace(0, 5.25 * 2 * np.pi, 900)
    r = 18 + t / t[-1] * 310
    c.line(np.c_[CX + r * np.cos(t - np.pi / 2), CY + r * np.sin(t - np.pi / 2)], 15)
    k = t > 4.25 * 2 * np.pi
    c.line(np.c_[CX + r * np.cos(t - np.pi / 2), CY + r * np.sin(t - np.pi / 2)][k], 28, red=True)


def residual(c):
    for i in range(4):
        y = 170 + i * 172
        box(c, 1290, y, 1640, y + 112, 11, 18)
        i < 3 and c.line([(1465, y + 118), (1465, y + 166)], 10)
    t = np.linspace(-np.pi / 2, np.pi / 2, 60)
    for a, b in ((226, 570), (398, 742)):
        red = a == 226
        c.line(
            np.c_[1655 + 165 * np.cos(t) * (1 if red else 0.62), (a + b) / 2 + (b - a) / 2 * np.sin(t)],
            26 if red else 9,
            red=red,
        )


def waves(c):
    x = np.linspace(1230, 1860, 200)
    for i in range(9):
        c.line(
            np.c_[x, 190 + i * 75 + 44 * np.sin((x - 1230) / 630 * 4 * np.pi + i * 0.55) * (1 - abs(i - 4) * 0.08)],
            26 if i == 1 else 10,
            red=i == 1,
        )


def sun(c):
    for i, a in enumerate(np.linspace(0, 2 * np.pi, 37)[:-1] - np.pi / 2):
        l = [330, 230, 280][i % 3]
        R = i % 9 == 0
        c.line(
            [(CX + 120 * np.cos(a), CY + 120 * np.sin(a)), (CX + l * np.cos(a), CY + l * np.sin(a))],
            24 if R else 10,
            red=R,
        )
    ring(c, CX, CY, 92, 11)
    hatch(c, CX, CY, 92, 0.6, 18, (4, 8))


def hexes(c):
    s = 78
    for q in range(-2, 3):
        for r in range(-2, 3):
            if abs(q + r) > 2:
                continue
            x, y = CX + s * 1.732 * (q + r / 2) * 0.98, CY + s * 1.5 * r * 0.98
            P = np.array(
                [[x + s * 0.9 * np.cos(a), y + s * 0.9 * np.sin(a)] for a in np.arange(7) * np.pi / 3 + np.pi / 6]
            )
            if (q, r) in ((0, -2), (0, -1), (1, -1)):
                c.poly(P, True)
            else:
                if (q - r) % 3 != 1:
                    for u in np.arange(-s * 0.7, s * 0.72, 19):
                        h = min(s * 0.76, (s * 0.9 - abs(u)) * 1.732) - 10
                        c.line([(x - h, y + u), (x + h, y + u)], 5)
                c.line(P, 10)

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
    def line(s, P, w=2., p=1., red=False, al=1., dash=None):
        s.ops.append(("line", bool(red), dict(P=np.array(P, float), w=w, al=al, dash=dash)))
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
            c.line(a["P"], a["w"], p, red, a["al"], a["dash"])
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