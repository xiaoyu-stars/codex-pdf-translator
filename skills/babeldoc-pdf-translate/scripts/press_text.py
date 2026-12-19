# SPDX-License-Identifier: AGPL-3.0-only
"""Line breaking and PDF text drawing for Chinese and Latin scientific typography."""

from pathlib import Path
import os, re, itertools, functools
from dataclasses import dataclass
import pymupdf as f

FONT_DIR = Path(
    os.environ.get(
        "PDF_TRANSLATOR_FONTS", str(Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts")
    )
)
ff = {"S": "simsun.ttc", "A": "arial.ttf", "B": "arialbd.ttf", "I": "ariali.ttf"}
fonts = {}


def prepare_fonts():
    missing = [name for name in ff.values() if not (FONT_DIR / name).is_file()]
    if missing:
        raise ValueError(
            "缺少字体 "
            + ", ".join(missing)
            + "。请用 PDF_TRANSLATOR_FONTS 指向包含授权字体的目录。"
        )
    fonts.update({k: f.Font(fontfile=str(FONT_DIR / name)) for k, name in ff.items()})
    if "simsun" not in fonts["S"].name.lower() or any(
        "arial" not in fonts[k].name.lower() for k in "ABI"
    ):
        raise ValueError("请核对宋体和 Arial 字体文件的实际名称。")


black = "10151B"
blue = "185B94"
dark = "101923"
slate = "425260"
pale = "B5C0C7"
W, H = 595.276, 841.89
L, R = 27, W - 27
gap = 18
opens = "（“‘「［《【〈〔〖([{"
closes = "，、。？！：；”" + "’」］》】〉〕〗）)]}?!;:,.%°′℃"
cjk = lambda c: 0x2E80 <= ord(c) <= 0xFFFF or c in "—…“”‘’"


@functools.lru_cache(maxsize=None)
def latin(c):
    return not cjk(c) and c not in "  "


@functools.lru_cache(maxsize=None)
def glyph(c, b, i):
    key = "S" if cjk(c) else "B" if b else "I" if i else "A"
    if not fonts[key].has_glyph(ord(c)):
        key = "S" if key != "S" else "A"
    gid = fonts[key].has_glyph(ord(c))
    if not gid:
        raise RuntimeError("missing " + c + " U+%04X" % ord(c))
    return key, gid, fonts[key].glyph_advance(ord(c))


@dataclass(slots=True)
class G:
    c: str
    fo: str
    id: int
    adv: float
    scale: float
    shift: float
    color: str
    weight: bool
    link: str
    type: str
    sep: float = 0
    can: bool = True
    stretch: float = 0


@dataclass(slots=True)
class Line:
    gl: list
    wid: float
    size: float
    left: float
    limit: float
    justify: bool
    group: str = ""
    index: int = 0
    count: int = 1
    extra: float = 0
    after: float = 0
    heading: str = ""
    rid: int = 0
    leading: float = 1.5

    @property
    def h(self):
        return self.leading * self.size


def measure(gl):
    if not gl:
        return 0
    return sum(g.adv + g.sep for g in gl) - gl[0].sep


def iscn(c):
    return "\u3400" <= c <= "\u9fff"


@functools.lru_cache(maxsize=1000)
def parse(text, bold=False, ink=black, mode="p"):
    arr = []
    keypattern = r"【([!$^~*])([^】]+)】|https?://[^\s。，）]+|[A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+\.[a-zA-Z]+|."
    tagend = text.find("。") + 1 if mode == "fig" else 0
    high = set()
    ital = set()
    if mode == "fig":
        for m in re.finditer(r"(?<=。) *[A-L](?:、[A-L])?(?= )", text):
            high.update(range(*m.span()))
    for m in re.finditer(keypattern, text):
        c = m[0]
        typ = m[1] or ""
        key = m.start()
        link = ""
        size = 1
        dy = 0
        cc = ink
        isbold = bold or key < tagend or key in high
        if typ:
            c = m[2]
            if typ == "~":
                ital.add(key)
            if typ == "*":
                isbold = True
            if typ == "!":
                size = 0.66
                dy = -0.36
                cc = blue
                link = "#" + c.split(",")[0].split("–")[0]
            if typ == "^":
                size = 0.68
                dy = -0.37
            if typ == "$":
                size = 0.69
                dy = 0.165
        if c.startswith(("http://", "https://")):
            link = c
            cc = blue
        if (
            "@" in c
            and not link
            and len(c) > 2
            and re.fullmatch(r"[\w.+-]+@[\w.-]+", c)
        ):
            link = "mailto:" + c
            cc = blue
        for a in c:
            fo, gid, w = glyph(a, isbold, key in ital)
            if a == " ":
                w = 0.21
            if mode != "ref" and a in "。，；、：？！":
                w = 0.78
            if mode != "ref" and a in "”（）“":
                w = 0.81
            g = G(a, fo, gid, w * size, size, dy, cc, isbold and fo == "S", link, typ)
            if arr:
                p = arr[-1]
                b = p.c
                if a == " ":
                    g.can = False
                    g.stretch = 0.84
                elif b == " ":
                    g.can = True
                elif a in closes or a in "—…" or b in opens or typ in ("!", "$", "^"):
                    g.can = False
                elif link and p.link == link:
                    g.can = b in "._-/" or a in "/"
                elif latin(a) and latin(b):
                    g.can = (
                        b in "/’"
                        or b == "-"
                        and a.isalpha()
                        and len(arr) > 9
                        and mode == "ref"
                    )
                elif b == "-" or a == "-":
                    g.can = False
                if (
                    iscn(a)
                    and latin(b)
                    and b not in "([/+-"
                    or iscn(b)
                    and latin(a)
                    and a not in ",.:;/%-)"
                    and not typ
                ):
                    g.sep = 0.13
                if a != " " and b != " " and (cjk(a) or cjk(b)) and not typ:
                    g.stretch = 1 if not a in closes and b not in opens else 0.38
                if mode == "ref" and link and p.link == link:
                    g.stretch = 0
                if (a in "（“" and b in "。，：、；") or (
                    b in "）”" and a in "，。；、："
                ):
                    g.sep = -0.17
            arr.append(g)
    flat = "".join(g.c for g in arr)
    if mode == "fig":
        for match in re.finditer(r"(?<=。) *[A-L](?:、[A-L])? ", flat):
            for jj in range(match.start() + 1, min(len(arr), match.end() + 1)):
                arr[jj].can = False
    if mode != "ref":
        for match in re.finditer(
            r"(?:\*{0,3}[pP]|N)\s*[=><≤≥]\s*\d+(?:\.\d+)?(?:–\d+)?|(?:图|表)\s*S?\d{1,2}[A-L]?(?:、[A-L])*|[A-Z]\s*端|(?:[A-Z]、){1,2}[A-Z] |\d+(?:\.\d+)?\s*(?:[μµmunpk]?[mLgM]|kDa|min|mmHg|°C|rpm|nm|ng|bp|kb|h)\b|(?:[−-]?\d+ )?× 10\d|(?:pH|图|表|外显子|内含子)\s*\d+(?:\.\d+)?|[A-Z][a-z]+ (?:t |[a-z]{5,})",
            flat,
        ):
            for ii in range(match.start() + 1, match.end()):
                arr[ii].can = False
        for j, g in enumerate(arr):
            if (
                g.link.startswith("http")
                and j
                and g.link == arr[j - 1].link
                and len(g.link) < 47
            ):
                g.can = False
    return arr


def wrap(t, width, sz, indent=0, bold=False, ink=black, mode="p", just=True):
    gl = parse(t, bold, ink, mode)
    if sz <= 0 or width <= indent:
        raise ValueError("栏宽不足或字号无效")
    i = 0
    result = []
    N = len(gl)
    while i < N:
        left = indent if len(result) == 0 else 0
        lim = (width - left) / sz
        while i < N and gl[i].c == " ":
            i += 1
        if i >= N:
            break
        j = i
        space = 0
        breaks = []
        while j < N:
            if j > i and gl[j].can:
                breaks.append(j)
            nxt = space + gl[j].adv + (gl[j].sep if j > i else 0)
            if nxt > lim + 0.002 and gl[j].c != " ":
                break
            space = nxt
            j += 1
        if j == N:
            end = N
        elif breaks:
            end = breaks[-1]
            # Avoid stranded one- or two-glyph last lines and unbreakable numeric units.
            for cut in reversed(breaks[-5:]):
                if cut < end - 4:
                    break
                if (
                    gl[cut - 1].c == " "
                    and cut >= 2
                    and gl[cut - 2].c.isdigit()
                    and re.match(
                        r"(?:µ|μ|°C|mL|mM|mg|min|ng|h\b|bp|kb|\%|nm|mm|g\b|kDa|rpm|Hz|nM|M\b)",
                        "".join(g.c for g in gl[cut : cut + 5]),
                    )
                ):
                    if cut > i + 6 and cut != breaks[0]:
                        end = breaks[breaks.index(cut) - 1]
                        continue
                if (
                    mode != "ref"
                    and (N - cut <= 4 or (N - cut < 9 and measure(gl[cut:]) < 4.85))
                    and cut > i + 7
                    and cut != breaks[0]
                ):
                    end = breaks[breaks.index(cut) - 1]
                    continue
                break
        else:
            end = max(i + 1, j)
        items = gl[i:end]
        while items and items[-1].c == " ":
            items = items[:-1]
        if not items:
            i = end
            continue
        w = measure(items) * sz
        align = just and end < N and w / (width - left) > 0.80
        result.append(Line(items, w, sz, left, width - left, align))
        i = end
    for j, a in enumerate(result):
        a.index = j
        a.count = len(result)
        a.group = mode
    return result


def blocks(items, sz, width, pars=4.0, first=True):
    out = []
    prev = ""
    for typ, t in items:
        head = typ.startswith("h")
        size = {"h1": sz * 1.28, "h2": sz * 1.065, "h3": sz * 1.015}.get(typ, sz)
        indent = (
            0
            if head or typ != "p" or prev.startswith("h") or (not prev and first)
            else 2 * sz
        )
        lines = wrap(
            t,
            width,
            size,
            indent,
            head,
            dark if head else black,
            mode=typ if head else "p",
            just=not head,
        )
        if head and len(lines) > 1:
            if "，" in t and "【" not in t:
                a, b = t.split("，", 1)
                a += "，"
            elif len(lines) == 2 and len(t) > 8 and "【" not in t:
                breaks = [
                    j
                    for j in range(2, len(t) - 1)
                    if t[j] not in closes
                    and t[j - 1] not in opens
                    and (t[j].isspace() or cjk(t[j]) or cjk(t[j - 1]))
                ]
                idx = min(breaks, key=lambda j: abs(j - len(t) * 0.58)) if breaks else 0
                a, b = t[:idx], t[idx:]
            else:
                a, b = "", ""
            if a.strip() and b.strip() and a + b == t:
                ls = [
                    wrap(q, width, size, 0, True, dark, mode=typ, just=False)[0]
                    for q in (a, b)
                ]
                if all(
                    measure(parse(u, True, dark, typ)) * size <= width for u in [a, b]
                ):
                    lines = ls
                    for j, l in enumerate(lines):
                        l.index = j
                        l.count = 2
        if not lines:
            raise RuntimeError((typ, t))
        extra = 10.5 if typ == "h1" else 8 if head else pars
        if prev.startswith("h"):
            extra = 4.3 if prev == "h1" else 3.2
        if head:
            lines[0].heading = t
        for line in lines:
            line.group = typ
        lines[0].extra = extra if out else 0
        out += lines
        prev = typ
    return out


def height(ll):
    if not ll:
        return 0
    return sum(l.h + l.extra + l.after for l in ll) - ll[0].extra - ll[-1].after


def split(ll, maxh=1000):
    if len(ll) < 2:
        return ll, []
    costs = []
    total = height(ll)
    y = 0
    for i in range(1, len(ll)):
        before = ll[i - 1]
        after = ll[i]
        y += before.h + before.after + (before.extra if i != 1 else 0)
        h1 = y - before.after
        h2 = total - y - after.extra
        delta = abs(h1 - h2)
        pen = 0
        if (
            before.group.startswith("h")
            or after.group.startswith("h")
            and after.index > 0
        ):
            pen += 250
        if after.index == 1:
            pen += 13
        if after.index == after.count - 1 and after.index != 0:
            pen += 13
        if after.index == 0:
            pen -= 2
        if h2 - h1 > 5:
            pen += 3
        if before.group == "ref" and after.index != 0:
            pen += 30
        costs.append((delta + pen + max(0, max(h1, h2) - maxh) * 3, i))
    i = min(costs)[1]
    return ll[:i], ll[i:]


def num(x):
    return f"{x:.4f}".rstrip("0").rstrip(".") or "0"


@functools.lru_cache(maxsize=None)
def color(x):
    return " ".join(num(int(x[i : i + 2], 16) / 255) for i in [0, 2, 4])


def draw(stream, usage, links, x, y, l):
    xx = x + l.left
    gl = l.gl
    if not gl:
        return
    sz = l.size
    q = sum(g.stretch for g in gl[1:])
    spare = l.limit - l.wid
    stretch = max(0, min(0.24 * sz, spare / q)) if l.justify and q else 0
    linepos = []
    link = ""
    lx = xx
    for j, g in enumerate(gl):
        if j:
            xx += g.sep * sz + g.stretch * stretch
        if g.link != link:
            if link:
                links.append((f.Rect(lx, y - sz * 0.93, xx, y + sz * 0.23), link))
            link = g.link
            lx = xx
        usage[g.fo][g.id] = g.c
        linepos.append((g, xx))
        xx += g.adv * sz
    if link:
        links.append((f.Rect(lx, y - sz * 0.93, xx, y + sz * 0.23), link))
    if xx > x + l.left + l.limit + 0.05 or xx > W + 0.01 or x < 0 or y < 0 or y > H:
        raise ValueError(f"文字越界 x={x:.1f} y={y:.1f} 到 {xx:.1f}")
    # Use explicit glyph positioning, preserving live, searchable text and real superscripts.
    for (fo, scale, shift, co, wt), chunk in itertools.groupby(
        linepos,
        lambda item: (
            item[0].fo,
            item[0].scale,
            item[0].shift,
            item[0].color,
            item[0].weight,
        ),
    ):
        chunk = list(chunk)
        xs = chunk[0][1]
        fs = sz * scale
        pref = f"q {color(co)} rg " + (
            f"{color(co)} RG 1 j {num(0.028 * fs)} w " if wt else ""
        )
        pref += f"BT /Fx{fo} {num(fs)} Tf {2 if wt else 0} Tr 1 0 0 1 {num(xs)} {num(H - y - sz * shift)} Tm ["
        seq = []
        buf = ""
        last = xs
        for g, xg in chunk:
            if abs(xg - last) > 0.001:
                if buf:
                    seq.append("<" + buf + ">")
                    buf = ""
                seq.append(num((last - xg) * 1000 / fs))
            buf += f"{g.id:04X}"
            last = xg + round(fonts[fo].glyph_advance(ord(g.c)) * 1000) * fs / 1000
        if buf:
            seq.append("<" + buf + ">")
        stream.append(pref + " ".join(seq) + "] TJ ET Q")


def embed(doc, origins, usage):
    doc.subset_fonts()
    # Explicit Unicode maps prevent PDF readers from substituting compatibility ideographs.
    for k, xr in origins.items():
        if not usage[k]:
            continue
        listing = [
            "/CIDInit /ProcSet findresource begin",
            "12 dict begin",
            "begincmap",
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
            "/CMapName /Adobe-Identity-UCS def",
            "/CMapType 2 def",
            "1 begincodespacerange",
            "<0000> <FFFF>",
            "endcodespacerange",
        ]
        arr = list(usage[k].items())
        for j in range(0, len(arr), 80):
            sub = arr[j : j + 80]
            listing.append(f"{len(sub)} beginbfchar")
            listing.extend(
                [
                    f"<{gid:04X}> <{c.encode('utf-16-be').hex().upper()}>"
                    for gid, c in sub
                ]
            )
            listing.append("endbfchar")
        listing += [
            "endcmap",
            "CMapName currentdict /CMap defineresource pop",
            "end",
            "end",
        ]
        cmap = doc.get_new_xref()
        doc.update_object(cmap, "<<>>")
        doc.update_stream(cmap, "\n".join(listing).encode())
        doc.xref_set_key(xr, "ToUnicode", str(cmap) + " 0 R")
