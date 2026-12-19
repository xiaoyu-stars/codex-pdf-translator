# SPDX-License-Identifier: AGPL-3.0-only
"""Codex paper layout. Work from an inspected BabelDOC monolingual proof."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unicodedata
from collections import defaultdict

from translate import ROOT, read, digest


def runtime():
    try:
        import pymupdf

        if tuple(map(int, pymupdf.__version__.split(".")[:2])) >= (1, 28):
            return
    except ImportError:
        pass
    exe = ROOT / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not exe.exists() or exe.resolve() == Path(sys.executable).resolve():
        raise SystemExit(
            "需要 PyMuPDF 1.28 或更高版本。可先运行 python translate.py setup。"
        )
    raise SystemExit(
        subprocess.call(
            [str(exe), "-X", "utf8", str(Path(__file__).resolve()), *sys.argv[1:]]
        )
    )


runtime()
import pymupdf as f
import press_text as ty

PAGE = f.Rect(0, 0, ty.W, ty.H)
AREA = f.Rect(ty.L, 42, ty.R, 804.5)
TAGS = re.compile(r"【[!$^~*]([^】]+)】")
BROKEN = re.compile(r"\{v\d+\}|</?style\b|[\ufffd\x00]|【[!$^~*]")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def dump(path, data):
    with path.open("x", encoding="utf8") as out:
        json.dump(data, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")


def simple(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def clear(s):
    return TAGS.sub(r"\1", s)


def geo(r):
    return [round(v, 3) for v in r]


def rectangle(seq, area=PAGE):
    r = f.Rect(seq)
    check(
        not r.is_empty
        and not r.is_infinite
        and (area + (-0.01, -0.01, 0.01, 0.01)).contains(r),
        f"无效坐标 {seq}",
    )
    return r


def fit(page):
    a = page.rect
    k = min(1, ty.W / a.width, ty.H / a.height)
    return f.Rect(
        (ty.W - a.width * k) / 2,
        (ty.H - a.height * k) / 2,
        (ty.W + a.width * k) / 2,
        (ty.H + a.height * k) / 2,
    )


def spans(page):
    lines = []
    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block.get("lines", []):
            ss = line["spans"]
            b = f.Rect(line["bbox"])
            text = "".join(s["text"] for s in ss).strip()
            if not text:
                continue
            big = max(ss, key=lambda s: s["size"])
            fs = big["size"]
            y = big["origin"][1]
            tt = ""
            for s in ss:
                v = s["text"]
                stripped = v.strip()
                if stripped and s["size"] < 0.84 * fs:
                    off = s["origin"][1] - y
                    tag = (
                        "!"
                        if s["color"] and re.fullmatch(r"[\d,–-]+", stripped)
                        else "$"
                        if off > 0.07 * fs
                        else "^"
                    )
                    v = "【" + tag + stripped + "】" + (" " if v.endswith(" ") else "")
                tt += v
            tt = re.sub(
                r"【!([\d,–-]+)】(?:【\^([,–-])】)?【!([\d,–-]+)】", r"【!\1\2\3】", tt
            )
            lines.append(
                dict(
                    box=geo(b),
                    text=tt.strip(),
                    size=round(fs, 2),
                    baseline=round(y, 2),
                    bold=bool(big["flags"] & 16),
                    rotated=abs(line["dir"][1]) > 0.001,
                )
            )
    return lines


def center(r):
    return (r.tl + r.br) * 0.5


def paragraphs(lines, cols, src_width):
    if not lines:
        return []
    import statistics

    median = statistics.median(l["size"] for l in lines)
    out = []
    for col in range(cols):
        part = [
            l for l in lines if cols == 1 or int(l["box"][0] >= src_width * 0.48) == col
        ]
        if not part:
            continue
        xmin = min(l["box"][0] for l in part)
        prev = None
        for line in sorted(part, key=lambda l: (l["baseline"], l["box"][0])):
            t = line["text"]
            sz = line["size"]
            x, y = line["box"][:2]
            ishead = (sz > median * 1.16 or line["bold"]) and len(t) < 90
            k = (
                "title"
                if sz > median * 1.75
                else "h2"
                if ishead
                else "fig"
                if re.match(r"^(?:图|表|Fig\.|Table)\s*\d", t)
                else "p"
            )
            new = (
                not prev
                or k != "p"
                or out[-1][0] in ("title", "h2")
                or line["baseline"] - prev["baseline"] > max(prev["size"], sz) * 1.82
                or x > xmin + 1.35 * sz
                or out[-1][1].endswith(("。", "？", "！"))
                and prev["box"][2] - xmin < 0.36 * src_width / cols
            )
            if new:
                out.append([k, t])
            else:
                a = out[-1][1]
                sep = (
                    " "
                    if (
                        a[-1].isascii()
                        and a[-1].isalnum()
                        and t[0].isascii()
                        and t[0].isalnum()
                    )
                    else ""
                )
                out[-1][1] = a + sep + t
            prev = line
    return out


def plan_page(n, src, proof, opt, base):
    # Crops are selected on the original. Each horizontal band between them reflows independently.
    rows = spans(proof)
    ss = spans(src)
    bounds = src.rect
    check(
        abs(bounds.width - proof.rect.width) < 1
        and abs(bounds.height - proof.rect.height) < 1,
        "底稿与原件尺寸不符",
    )
    for key, p in [("en", src), ("zh", proof)]:
        p.get_pixmap(matrix=f.Matrix(1.45, 1.45)).save(str(base / f"{n:04}-{key}.png"))
    images = [
        f.Rect(j["bbox"]) & bounds
        for j in src.get_image_info()
        if f.Rect(j["bbox"]).get_area() > 300
    ]
    paths = [
        f.Rect(a["rect"]) for a in src.get_drawings() if a["rect"].get_area() > 1600
    ]
    dump(
        base / f"{n:04}.json",
        {
            "size": geo(bounds),
            "original": ss,
            "translated": rows,
            "images": list(map(geo, images)),
            "large_vectors": list(map(geo, paths)),
        },
    )
    if opt.get("keep"):
        return {"number": n, "keep": True, "frames": []}
    regs = opt.get("protect", [])
    regions = sorted([rectangle(o["clip"], bounds) for o in regs], key=lambda r: r.y0)
    notes = []
    if src.rotation or proof.rotation:
        notes.append("有旋转，请先规范副本方向或改用保留版式模式")
    if any(
        l["rotated"]
        for l in rows
        if not any(r.contains(center(f.Rect(l["box"]))) for r in regions)
    ):
        notes.append("竖排或旋转文字")
    if any(
        not any((im & r).get_area() >= im.get_area() * 0.95 for r in regions)
        for im in images
        if im.get_area() > 1200
    ):
        notes.append("存在未保护的图片，核对图版")
    if (
        any(not any(r.contains(center(v)) for r in regions) for v in paths)
        or len(src.get_drawings()) > 40
        and not regions
    ):
        notes.append("检测到矢量图形或表格，核对保护范围")
    if not rows:
        notes.append("无可重排文字，检查扫描件或全文图片")
    frames = []
    top = AREA.y0
    bottom = AREA.y1
    last = 0
    for i, r in enumerate(regions + [None]):
        sy = r.y0 if r else bounds.y1 + 1
        check(sy >= last, "同一高度的图须合并保护或手工编排")
        group = [l for l in rows if last <= center(f.Rect(l["box"])).y < sy]
        lim = bottom
        if r:
            option = next(o for o in regs if f.Rect(o["clip"]) == r)
            auto = r * (bounds.torect(fit(src)))
            if abs(auto.width - r.width) < 0.01 and abs(auto.height - r.height) < 0.01:
                dx, dy = (
                    round((auto.x0 - r.x0) * 2) / 2,
                    round((auto.y0 - r.y0) * 2) / 2,
                )
                auto = r + (dx, dy, dx, dy)
            box = rectangle(option.get("box", geo(auto)))
            lim = box.y0 - 6
        if group:
            guess = (
                2
                if sum(l["box"][0] > bounds.width * 0.48 for l in group) >= 3
                and sum(l["box"][2] < bounds.width * 0.53 for l in group) >= 3
                else 1
            )
            cols = int(opt.get("columns", guess))
            if cols == 2 and any(
                l["box"][0] < bounds.width * 0.35 and l["box"][2] > bounds.width * 0.65
                for l in group
            ):
                notes.append("通栏与双栏混排，请拆框")
            frames.append(
                {
                    "box": geo(f.Rect(AREA.x0, top, AREA.x1, lim)),
                    "columns": cols,
                    "blocks": paragraphs(group, cols, bounds.width),
                }
            )
        if r:
            if any(
                r.y0 <= center(f.Rect(l["box"])).y < r.y1
                and not r.contains(center(f.Rect(l["box"])))
                for l in rows
            ):
                notes.append("图旁还有独立文字，请用坐标索引补入单独文本框")
            frames.append(
                {"box": geo(box), "clip": geo(r), "label": option.get("label", "")}
            )
            top = box.y1 + 7
            last = r.y1
    return {"number": n, "review": list(dict.fromkeys(notes)), "frames": frames}


def draft(a):
    orig = a.source.resolve()
    mono = a.mono.resolve()
    check(orig != mono, "原文和译文路径相同")
    regs = read(a.regions) if a.regions else {}
    with f.open(orig) as src, f.open(mono) as tr:
        check(len(src) == len(tr) > 0, "必须使用等页数的单语底稿")
        check(set(regs) <= set(map(str, range(1, len(src) + 1))), "regions 含无效页码")
        a.out.mkdir(parents=True, exist_ok=False)
        prv = a.out / "inspect"
        prv.mkdir()
        pages = [
            plan_page(i + 1, src[i], tr[i], regs.get(str(i + 1), {}), prv)
            for i in range(len(src))
        ]
        m = dict(
            version=1,
            source=str(orig),
            source_hash=digest(orig),
            mono=str(mono),
            mono_hash=digest(mono),
            title=src.metadata.get("title") or orig.stem,
            header="",
            doi="",
            footer="",
            pages=pages,
        )
        dump(a.out / "plan.json", m)
        print(
            "已生成",
            a.out / "plan.json",
            "。逐页复核",
            prv,
            "。需重点处理",
            [p["number"] for p in pages if p.get("review")],
        )


def layout(box, fr, config):
    cols = fr.get("columns", 1)
    check(cols in [1, 2], "只支持单栏或双栏文本框")
    width = (box.width - (cols - 1) * ty.gap) / cols
    check(width > 40, "文本栏太窄")
    sz = fr.get("size", config.get("body_size", 9.5))
    lead = fr.get("leading", config.get("leading", 1.5))
    check(
        1 <= lead <= 2.5 and 6 <= sz <= 42 and 6 <= fr.get("ref_size", 7.85) <= 24,
        "请检查字号和行距",
    )
    check(
        fr.get("paragraph_gap", 5) >= 0 and fr.get("ref_gap", 2) >= 0,
        "段间距不能为负值",
    )
    sp = fr.get("paragraph_gap", 5)
    ll = []
    for block in fr["blocks"]:
        k, t = block[:2]
        t = t.strip()
        check(
            t and not BROKEN.search(clear(t)) and "\n" not in t and "\r" not in t,
            f"正文为空、含未处理标记或段内换行 {t[:50]}",
        )
        if k == "ref":
            num = int(block[2])
            part = ty.wrap(t, width - 21, fr.get("ref_size", 7.85), mode=k, just=False)
            for l in part:
                l.left += 21
            part[0].rid = num
            extra = fr.get("ref_gap", 2)
        elif k in ("h1", "h2", "h3", "p", "c"):
            if k.startswith("h"):
                part = ty.blocks([(k, t)], sz, width, sp)
                extra = 10.5 if k == "h1" else 8
            else:
                indent = 2 * sz if k == "p" and ll and ll[-1].group in ("p", "c") else 0
                part = ty.wrap(t, width, sz, indent, mode="p")
                for l in part:
                    l.group = k
                extra = sp
            if ll and ll[-1].group.startswith("h"):
                extra = 4.3 if ll[-1].group == "h1" else 3.2
        else:
            sizes = {
                "title": 26.4,
                "original": 13.1,
                "author": 10.05,
                "ab": 11.45,
                "af": 8.25,
                "fig": 8.5,
                "small": 8.6,
                "label": 11.4,
            }
            check(k in sizes, "未知段落类型 " + k)
            size = fr.get("size", sizes[k])
            part = ty.wrap(
                t,
                width,
                size,
                0,
                k in ("title", "author", "label"),
                ty.slate if k == "original" else ty.black,
                k,
                k in ("ab", "af", "fig"),
            )
            extra = sp
        check(
            simple(clear(t)) == simple("".join(g.c for line in part for g in line.gl)),
            "换行后文字不匹配 " + t[:40],
        )
        for line in part:
            line.leading = lead
        part[0].extra = extra if ll else 0
        ll.extend(part)
    parts = ty.split(ll, box.height) if cols == 2 else [ll]
    needed = max(map(ty.height, parts))
    check(
        needed <= box.height + 0.03,
        f"文字溢出 {needed - box.height:.1f} pt，所需 {needed:.1f} pt",
    )
    return [(box.x0 + j * (width + ty.gap), part) for j, part in enumerate(parts)]


def supported(uri):
    return (
        isinstance(uri, str)
        and uri.lower().startswith(("https://", "http://", "mailto:"))
        and not re.search(r"[\x00-\x1f]", uri)
    )


def uri(p, r, u):
    if supported(u):
        p.insert_link({"kind": 2, "from": r, "uri": u})


class Paper:
    def __init__(self, plan, src):
        self.plan = plan
        self.src = src
        self.doc = f.open()
        self.usage = defaultdict(dict)
        self.origins = {}
        self.heads = []
        self.figures = []
        self.crops = []
        self.refs = {}
        self.links = defaultdict(list)
        self.log = []
        self.notes = []

    def rule(self, x, y, x2, y2):
        self.stream.append(
            f"q .35 .40 .44 RG .5 w {x} {ty.H - y} m {x2} {ty.H - y2} l S Q"
        )

    def at(self, x, y, size, t, bold=False, co=ty.black, right=False):
        if not t:
            return 0
        gl = ty.parse(t, bold, co, "simple")
        w = ty.measure(gl) * size
        x = x - w if right else x
        check(x >= 0 and x + w <= ty.W and 0 < y < ty.H, "页眉页脚或标签越界")
        ty.draw(
            self.stream,
            self.usage,
            self.links[self.n],
            x,
            y,
            ty.Line(gl, w, size, 0, w, False),
        )
        return w

    def column(self, x, y, ls):
        for idx, line in enumerate(ls):
            if idx:
                y += line.extra
            if line.heading:
                self.heads.append((line.group, clear(line.heading), self.n, y))
            if line.rid:
                check(line.rid not in self.refs, "参考文献编号重复 " + str(line.rid))
                self.refs[line.rid] = (self.n, x, y)
                self.at(
                    x,
                    y + 0.89 * line.size,
                    line.size,
                    str(line.rid) + ".",
                    True,
                    ty.slate,
                )
            base = y + 0.89 * line.size
            ty.draw(self.stream, self.usage, self.links[self.n], x, base, line)
            self.log.append(
                [
                    self.n,
                    line.group,
                    round(x + line.left, 3),
                    round(base, 3),
                    round(line.size, 4),
                    line.leading,
                    "".join(g.c for g in line.gl),
                ]
            )
            y += line.h + line.after
        return y

    def make(self, n, page):
        self.n = n
        self.stream = []
        p = self.doc.new_page(width=ty.W, height=ty.H)
        if page.get("keep"):
            check(not page.get("frames"), "保留原文的页不能同时排版")
            self.crops.append((n, self.src[n - 1].rect, fit(self.src[n - 1]), True))
            return
        check(not page.get("review"), f"请处理本页待复核项 {page.get('review')}")
        check(page.get("frames"), "空白版面，请检查扫描件或版式")
        for k, fp in ty.ff.items():
            if k not in self.origins:
                self.origins[k] = p.insert_font(
                    fontname="Fx" + k, fontfile=str(ty.FONT_DIR / fp)
                )
            else:
                xr = self.doc.xref_get_key(p.xref, "Resources")[1].split()[0]
                self.doc.xref_set_key(
                    int(xr), "Font/Fx" + k, str(self.origins[k]) + " 0 R"
                )
        head = page.get("header", self.plan.get("header", ""))
        doi = page.get("doi", self.plan.get("doi", ""))
        if head or doi:
            w1 = self.at(ty.L, 25.6, 8.6, head, True)
            w2 = self.at(ty.R, 25.6, 8.45, doi, False, ty.blue, True)
            check(w1 + w2 < ty.R - ty.L - 6, "页眉过长")
            self.rule(ty.L, 31.8, ty.R, 31.8)
        foot = self.plan.get("footer", "")
        self.rule(ty.L, 812.7, ty.R, 812.7)
        w = self.at(ty.L, 827.5, 8.5, foot, True, ty.blue)
        check(w < ty.R - ty.L - 36, "页脚过长")
        self.at(ty.R, 827.5, 9.1, str(n), True, ty.dark, True)
        used = []
        for j, fr in enumerate(page["frames"], 1):
            try:
                box = rectangle(fr["box"])
                check(
                    box.y1 <= 810 and (box.y0 >= 33 or not (head or doi)),
                    "覆盖页眉或页脚",
                )
                check(all((b & box).get_area() < 0.05 for b in used), "与其他框重叠")
                used.append(box)
                if "clip" in fr:
                    check(not fr.get("blocks"), "保护框不可同时含正文")
                    r = rectangle(fr["clip"], self.src[n - 1].rect)
                    self.crops.append((n, r, box, False))
                    if fr.get("label"):
                        self.figures.append((n, fr["label"], box.y0))
                else:
                    check(fr.get("blocks"), "空框")
                    for x, part in layout(box, fr, self.plan):
                        y = self.column(x, box.y0, part)
                        check(y <= box.y1 + 0.035, f"栏底越界 {y - box.y1:.1f} pt")
                if fr.get("rule"):
                    self.rule(box.x0, box.y1, box.x1, box.y1)
            except (KeyError, ValueError, TypeError, IndexError, RuntimeError) as e:
                raise ValueError(f"框 {j} {e}") from e
        x = self.doc.get_new_xref()
        self.doc.update_object(x, "<<>>")
        self.doc.update_stream(x, ("\n".join(self.stream)).encode())
        p.set_contents(x)

    def check_coverage(self):
        # An identical text sequence is not required after scientific proofreading.
        # Spot material omissions, ignoring areas explicitly kept as original art.
        from collections import Counter

        with f.open(self.plan["mono"]) as proof:
            check(len(proof) == len(self.src), "底稿页数有变")
            for n, page in enumerate(self.plan["pages"], 1):
                if page.get("keep"):
                    continue
                cuts = [f.Rect(fr["clip"]) for fr in page["frames"] if "clip" in fr]
                raw = "".join(
                    row["text"]
                    for row in spans(proof[n - 1])
                    if not any(r.contains(center(f.Rect(row["box"]))) for r in cuts)
                )
                new = "".join(row[-1] for row in self.log if row[0] == n)
                new += (
                    page.get("header", self.plan.get("header", ""))
                    + page.get("doi", self.plan.get("doi", ""))
                    + self.plan.get("footer", "")
                )

                def han(t):
                    return Counter(re.findall(r"[\u3400-\u9fff]", t))

                before = han(raw)
                missing = sum((before - han(new)).values())
                if missing > max(12, 0.08 * sum(before.values())):
                    self.notes.append(
                        f"第 {n} 页与底稿相比有 {missing} 个汉字未匹配，请核对是否漏段或改译"
                    )
                if len(simple(clear(raw))) > 120 and len(simple(new)) < 0.55 * len(
                    simple(clear(raw))
                ):
                    self.notes.append(f"第 {n} 页文字量明显减少，检查底稿与版式稿")

    def finish(self):
        if self.origins:
            ty.embed(self.doc, self.origins, self.usage)
        for n, r, box, keep in self.crops:
            p = self.doc[n - 1]
            if keep:
                p.show_pdf_page(box, self.src, n - 1)
                continue
            with f.open() as cp:
                cp.insert_pdf(
                    self.src, from_page=n - 1, to_page=n - 1, links=False, annots=False
                )
                cp[0].clip_to_rect(r)
                p.show_pdf_page(box, cp, 0, clip=r)
        for n, links in self.links.items():
            p = self.doc[n - 1]
            for r, u in links:
                if u.startswith("#"):
                    if u[1:].isdigit() and int(u[1:]) in self.refs:
                        pn, x, y = self.refs[int(u[1:])]
                        p.insert_link(
                            {
                                "kind": 1,
                                "from": r,
                                "page": pn - 1,
                                "to": f.Point(max(0, x - 26), max(0, y - 35)),
                            }
                        )
                    else:
                        self.notes.append(f"第 {n} 页引文未关联条目 {u}")
                else:
                    uri(p, r, u)
        toc = [[1, self.plan["title"], 1, 0.0]]
        for k, t, n, y in self.heads:
            lvl = min(toc[-1][0] + 1, {"h1": 2, "h2": 3, "h3": 4}[k])
            toc.append([lvl, t, n, max(0.0, y - 28)])
        if self.figures:
            toc.append([2, "图表索引", self.figures[0][0], 0.0])
            toc.extend([[3, t, n, max(0.0, y - 35)] for n, t, y in self.figures])
        self.toc = toc
        self.meta(self.doc, "中文译本")

    def meta(self, doc, label):
        doc.set_toc(self.toc, collapse=2)
        doc.set_metadata(
            {
                "title": self.plan["title"] + "｜" + label,
                "subject": "非官方中文译本",
                "author": self.src.metadata.get("author", ""),
                "creator": "Codex",
                "producer": "BabelDOC / PyMuPDF",
            }
        )

    def pair(self, mono, target):
        with f.open() as pair:
            for _ in mono:
                pair.new_page(width=2 * ty.W, height=ty.H)
            for i in range(len(mono)):
                p = pair[i]
                for j, d in enumerate([self.src, mono]):
                    box = fit(d[i]) + (j * ty.W, 0, j * ty.W, 0)
                    p.show_pdf_page(box, d, i)
                    for link in d[i].get_links():
                        r = link["from"] * d[i].rect.torect(box)
                        if link["kind"] == 2:
                            uri(p, r, link["uri"])
                        elif link["kind"] in (1, 4) and 0 <= link.get("page", -1) < len(
                            d
                        ):
                            idx = link["page"]
                            pt = link.get("to")
                            if not isinstance(pt, f.Point):
                                dest = link.get("dest", "").split()
                                pt = f.Point(
                                    0,
                                    max(0, d[idx].rect.height - float(dest[-1]) - 25)
                                    if len(dest) == 5 and dest[0] == "/FitR"
                                    else 0,
                                )
                            to = pt * d[idx].rect.torect(fit(d[idx])) + f.Point(
                                j * ty.W, 0
                            )
                            p.insert_link({"kind": 1, "from": r, "page": idx, "to": to})
            self.meta(pair, "中英对照版")
            pair.save(target, garbage=4, deflate=True)


def inspect_output(paper, mono, pair, base):
    src = paper.src
    check(len(src) == len(mono) and (pair is None or len(pair) == len(src)), "页数变化")
    matches = []
    seen = set()
    rows = defaultdict(list)
    for n, kind, x, y, sz, leading, s in paper.log:
        rows[n].append(s)
    for i, p in enumerate(mono):
        n = i + 1
        t = simple(p.get_text())
        check(
            len(t) > 0
            or paper.plan["pages"][i].get("keep")
            or any(a[0] == n for a in paper.crops),
            f"第 {n} 页空白",
        )
        for s in rows[n]:
            check(simple(s) in t, f"第 {n} 页缺失可检索文字 {s[:28]}")
        for xr, _, _, name, tag, *_ in p.get_fonts():
            if tag.startswith("Fx") and xr not in seen:
                check(mono.extract_font(xr)[3], f"字体 {name} 未嵌入")
                seen.add(xr)
        if pair is not None:
            left = pair[i].get_text(clip=(0, 0, ty.W, ty.H))
            right = pair[i].get_text(clip=(ty.W, 0, ty.W * 2, ty.H))
            check(simple(right) == t, f"第 {n} 页右侧文字与单语版不匹配")
            if simple(left) != simple(src[i].get_text()):
                paper.notes.append(
                    f"第 {n} 页原文提取有差异，核对出血边、旋转和图中文字"
                )
        for prefix, pg, z in [
            ("mono", p, 1.5),
            ("dual", pair[i] if pair is not None else None, 1.15),
        ]:
            if pg is not None:
                pg.get_pixmap(matrix=f.Matrix(z, z)).save(
                    str(base / f"{prefix}-{n:04}.png")
                )
    for n, r, box, keep in paper.crops:
        # Same-scale rendering is directly comparable when origins fall on the same raster grid.
        points = (box.x0 - r.x0, box.y0 - r.y0)
        comparable = max(
            abs(box.width - r.width), abs(box.height - r.height)
        ) < 0.002 and all(abs(v * 2 - round(v * 2)) < 0.002 for v in points)
        status = "visual"
        if comparable:
            a = src[n - 1].get_pixmap(matrix=f.Matrix(2, 2), clip=r)
            b = mono[n - 1].get_pixmap(matrix=f.Matrix(2, 2), clip=box)
            if (a.width, a.height, a.samples) == (b.width, b.height, b.samples):
                status = "pixel_match"
            else:
                paper.notes.append(f"第 {n} 页保护区域渲染有差异，放大核对图内细节")
        else:
            paper.notes.append(f"第 {n} 页保护区域有缩放或非整数位移，请目视核对")
        matches.append({"page": n, "box": geo(box), "result": status})
    return {
        "pages": len(mono),
        "bookmarks": len(mono.get_toc()),
        "references": len(paper.refs),
        "figures": matches,
        "review": sorted(set(paper.notes)),
        "lines": len(paper.log),
        "body_size": paper.plan.get("body_size", 9.5),
        "leading": paper.plan.get("leading", 1.5),
        "fonts": [a.name for a in ty.fonts.values()],
    }


def render(a):
    m = read(a.plan)
    check(m["version"] == 1 and m["title"].strip(), "请核对标题和版式版本")
    check(not a.out.exists(), "请使用新输出目录，避免覆盖已有文件")
    for k in ("source", "mono"):
        check(digest(Path(m[k])) == m[k + "_hash"], k + " 已改变，请重新生成版式稿")
    ty.prepare_fonts()
    with f.open(m["source"]) as src:
        check(
            [p.get("number") for p in m["pages"]] == list(range(1, len(src) + 1)),
            "请勿遗漏、重排或添加页面",
        )
        paper = Paper(m, src)
        errs = []
        for page in m["pages"]:
            try:
                paper.make(page["number"], page)
            except (KeyError, TypeError, IndexError, ValueError, RuntimeError) as e:
                errs.append(f"第 {page['number']} 页 {e}")
        check(not errs, "\n".join(errs))
        if a.check_only:
            print("版面预检通过，页数", len(src), "。仍需正式导出并目视复核。")
            return
        paper.check_coverage()
        paper.finish()
        a.out.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=a.out.parent) as temp:
            root = Path(temp) / "result"
            root.mkdir()
            prv = root / "review"
            prv.mkdir()
            mono = root / "中文译本.pdf"
            dual = root / "中英对照版.pdf"
            paper.doc.save(mono, garbage=4, deflate=True)
            paper.doc.close()
            with f.open(mono) as pdf:
                if a.format != "mono":
                    paper.pair(pdf, dual)
                paired = f.open(dual) if dual.exists() else None
                try:
                    report = inspect_output(paper, pdf, paired, prv)
                finally:
                    if paired is not None:
                        paired.close()
            dump(root / "qa.json", report)
            dump(root / "lines.json", paper.log)
            if a.format == "dual":
                mono.unlink()
            check(not a.out.exists(), "目标目录已存在")
            root.rename(a.out.resolve())
    print(
        "已导出", a.out, "。请复核 qa.json 与 review，自动提醒", len(report["review"])
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="cmd", required=True)
    commands.add_parser("doctor")
    d = commands.add_parser("draft")
    d.add_argument("source", type=Path)
    d.add_argument("mono", type=Path)
    d.add_argument("--regions", type=Path)
    r = commands.add_parser("render")
    r.add_argument("plan", type=Path)
    r.add_argument("--format", choices=["both", "dual", "mono"], default="both")
    r.add_argument("--check-only", action="store_true")
    for sub in (d, r):
        sub.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.cmd == "doctor":
        ty.prepare_fonts()
        print(
            "PyMuPDF",
            f.__version__,
            " / ".join(font.name for font in ty.fonts.values()),
            "A4 9.5pt × 1.5",
        )
    elif args.cmd == "draft":
        draft(args)
    else:
        render(args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8")
    try:
        main()
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, IndexError) as err:
        print("ERROR:", err, file=sys.stderr)
        raise SystemExit(2)
