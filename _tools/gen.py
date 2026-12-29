import pymupdf, re, os, html, shutil, sys

PDF = "/mnt/user-data/uploads/add-ons.pdf"
UP = "/mnt/user-data/uploads"
OUT = "/mnt/user-data/outputs/oxygen-addons-site"
BUILD_L2 = {"Git Client Add-on"}          # add-ons converted so far
FIRST, LAST = 6, 178                      # 0-based PDF pages 7..179
doc = pymupdf.open(PDF)
E = html.escape


def norm(s):
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s).strip().lower()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


raw = [(l, re.sub(r"^\d+\.\s+", "", t), p - 1) for l, t, p in doc.get_toc() if 7 <= p <= 179]
CAT_FILES = ["overview", "ai-addons", "collaboration-addons", "conversion-addons", "dita-editing-addons",
             "terminology-addons", "translation-addons", "productivity-addons", "development-addons", "other-addons"]
CAT_DESC = {
    "Artificial Intelligence": "Use AI-powered tools to streamline content creation and enhance productivity.",
    "Collaboration": "Useful add-ons to help writers work together.",
    "Conversions": "Useful add-ons to migrate or convert content.",
    "DITA Editing": "Useful add-ons which enhance the editing experience.",
    "Terminology": "Useful add-ons for terminology checking.",
    "Translation": "Useful add-ons to help with the translation workflow.",
    "Productivity": "Useful add-ons to improve productivity.",
    "Development": "Useful add-ons for XSLT and schema developers.",
    "Others": "Other useful add-ons.",
}
VIDEOS = [("01:37", "AI-Generated New Document Creation", "https://www.oxygenxml.com/demo/wn28_ai_new_document_creation.html"),
          ("07:23", "Transform JSON Documents with XSLT/XQuery", "https://www.oxygenxml.com/demo/transform_json_documents_with_xquery.html"),
          ("07:00", "Introducing the Apply All Default Quick Fix Proposals Tool", "https://www.oxygenxml.com/demo/apply_qf.html")]

# ---------------------------------------------------------------- PDF parsing
LABELS = {"note", "important", "attention", "warning", "caution", "restriction", "tip", "danger", "remember", "notice", "fastpath", "trouble"}
MARK = re.compile(r"^(?:(•|◦)\s?|(\d+\.|[a-z]\.)\s)")
XREF = re.compile(r"\(\s*on page\s*\d*\s*\)?|^\s*\d+\s*\)", re.I)


def kind(s):
    f = s["font"]
    if "Courier" in f: return "code"
    if "Oblique" in f and s["color"] == 128: return "xref"
    if "Bold" in f and "Roboto" in f: return "b"
    return "n"


class Node:
    def __init__(s, level, title, page, y=0):
        s.level, s.title, s.page, s.y = level, title, page, y
        s.body, s.parent, s.kids, s.id, s.file = [], None, [], None, None


nodes = []
saved_imgs = {}
NOTE_ICONS = set()
NOTE_TYPES = set()
PREV_NOTE = [None]
os.makedirs(OUT + "/img/doc", exist_ok=True)


def save_clip(page, rect, dpi, name):
    pm = page.get_pixmap(clip=pymupdf.Rect(rect), dpi=dpi, alpha=True)
    pm.save(f"{OUT}/img/doc/{name}")
    return f"img/doc/{name}"


def spans_of(ln, links):
    out = []
    for sp in ln["spans"]:
        k = kind(sp); t = sp["text"]
        if k == "xref":
            t = XREF.sub("", t); k = "n"
            if not t.strip(): continue
        if not t: continue
        c = pymupdf.Point((sp["bbox"][0] + sp["bbox"][2]) / 2, (sp["bbox"][1] + sp["bbox"][3]) / 2)
        lk = None
        for r, l in links:
            if c in r:
                lk = ("u", l["uri"]) if l["kind"] == 2 else ("g", l["page"], l["to"].y); break
        out.append(dict(t=t, k=k, link=lk, x=sp["bbox"][0]))
    return out


TCOUNT = [0]


def cell_html(page, pn, bbox, links):
    if not bbox: return ""
    d = page.get_text("dict", clip=pymupdf.Rect(bbox))
    lines, imgs = [], []
    for b in d["blocks"]:
        if b["type"] == 1: imgs.append(b["bbox"]); continue
        if b["type"] != 0: continue
        for ln in b["lines"]:
            sp = spans_of(ln, links)
            if sp and "".join(x["t"] for x in sp).strip():
                lines.append(dict(spans=sp, y0=ln["bbox"][1], y1=ln["bbox"][3], x0=ln["bbox"][0], x1=ln["bbox"][2]))
    lines.sort(key=lambda L: (L["y0"], L["x0"]))
    merged = []
    for L in lines:
        for M in merged:
            if abs((M["y0"] + M["y1"]) / 2 - (L["y0"] + L["y1"]) / 2) < 3 and (0 <= L["x0"] - M["x1"] < 40 or 0 <= M["x0"] - L["x1"] < 40):
                M["spans"] = sorted(M["spans"] + L["spans"], key=lambda q: q["x"])
                M["x0"] = min(M["x0"], L["x0"]); M["x1"] = max(M["x1"], L["x1"]); break
        else: merged.append(L)
    for bb in imgs:
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        if w < 2 or h < 2 or w >= 30 or h >= 30: continue
        TCOUNT[0] += 1
        sp = dict(t="", k="img", link=None, x=bb[0], src=save_clip(page, bb, 192, f"p{pn+1}-t{TCOUNT[0]}.png"))
        cy = (bb[1] + bb[3]) / 2
        near = [M for M in merged if abs(cy - (M["y0"] + M["y1"]) / 2) <= (M["y1"] - M["y0"]) / 2 + 4]
        if near:
            M = min(near, key=lambda M: abs(cy - (M["y0"] + M["y1"]) / 2)); i = 0
            while i < len(M["spans"]) and M["spans"][i]["x"] < bb[0]: i += 1
            M["spans"].insert(i, sp)
        else:
            merged.append(dict(spans=[sp], y0=bb[1], y1=bb[3], x0=bb[0], x1=bb[2]))
    merged.sort(key=lambda L: (L["y0"], L["x0"]))
    txt = lambda L: "".join(x["t"] for x in L["spans"] if x["k"] != "img").strip()
    bullets = any(txt(L).startswith("•") for L in merged)
    groups, cur = [], None
    for L in merged:
        if bullets and txt(L).startswith("•"):
            for x in L["spans"]:
                if x["k"] != "img": x["t"] = re.sub(r"^\s*•\s*", "", x["t"]); break
            cur = [L]; groups.append(cur)
        elif cur is not None and L["y0"] - cur[-1]["y0"] <= 21: cur.append(L)
        else: cur = [L]; groups.append(cur)
    if not groups: return ""
    if bullets: return '<ul class="ul">' + "".join(f'<li class="li">{para_html(g)}</li>' for g in groups) + "</ul>"
    if len(groups) == 1: return para_html(groups[0])
    return "".join(f'<p class="p">{para_html(g)}</p>' for g in groups)


class _RT:
    def __init__(s, bbox, rows): s.bbox = bbox; s.rows = rows; s.col_count = len(rows[0].cells) if rows else 0
class _RR:
    def __init__(s, cells): s.cells = cells

def rule_tables(page):
    """Tables read from the PDF's drawn light-grey hairline rules (row = gap between horizontal rules)."""
    def grey(c): return c and len(c) == 3 and all(abs(v - 0.933) < 0.02 for v in c)
    H, V = [], []
    for d in page.get_drawings():
        if d["type"] != "s" or not grey(d.get("color")): continue
        r = d["rect"]
        if r.height < 1 and r.width > 60: H.append((round(r.y0, 1), r.x0, r.x1))
        elif r.width < 1 and r.height > 8: V.append((round(r.x0), r.y0, r.y1))
    if not H or not V: return []
    xr = max(x1 for _, _, x1 in H)
    segs = sorted((y0, y1) for _, y0, y1 in V); merged = []
    for a, b in segs:
        if merged and a <= merged[-1][1] + 2: merged[-1][1] = max(merged[-1][1], b)
        else: merged.append([a, b])
    out = []
    for a, b in merged:
        cols = sorted(set(x for x, y0, y1 in V if y0 < b and y1 > a))
        if len(cols) < 2: continue
        xs = cols + [xr]
        ys = sorted(set(y for y, _, _ in H if a - 1 <= y <= b + 1) | {round(a, 1), round(b, 1)})
        bounds = [y for i, y in enumerate(ys) if i == 0 or y - ys[i - 1] > 2]
        if len(bounds) < 3: continue
        rows = [_RR([pymupdf.Rect(xs[j], y0, xs[j + 1], y1) for j in range(len(xs) - 1)]) for y0, y1 in zip(bounds, bounds[1:])]
        out.append(_RT((xs[0], bounds[0], xs[-1], bounds[-1]), rows))
    return out

def page_items(pn):
    page = doc[pn]
    links = []
    for l in page.get_links():
        if l["kind"] in (1, 2): links.append((pymupdf.Rect(l["from"]), l))
    tabs = []
    try:
        for tb in page.find_tables().tables:
            if len(tb.rows) >= 2 and tb.col_count >= 2: tabs.append(tb)
        # find_tables can swallow neighbouring tables and split rows per text line;
        # when the drawn rules disagree with it, trust the rules.
        rt = rule_tables(page)
        if rt and len(rt) != len(tabs): tabs = rt
    except Exception as e:
        print("table err", pn + 1, e, file=sys.stderr)

    def in_tab(bb):
        cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
        return any(t.bbox[0] <= cx <= t.bbox[2] and t.bbox[1] <= cy <= t.bbox[3] for t in tabs)

    lines, imgs = [], []
    for b in page.get_text("dict")["blocks"]:
        if b["type"] == 1:
            imgs.append(b["bbox"]); continue
        if b["type"] != 0: continue
        for ln in b["lines"]:
            bb = ln["bbox"]
            txt = "".join(s["text"] for s in ln["spans"])
            ishead = ln["spans"][0]["size"] >= 11.5 and "Bold" in ln["spans"][0]["font"] and ln["spans"][0]["color"] in (0x333333, 2440033)
            if not txt.strip() or (in_tab(bb) and not ishead): continue
            if bb[1] < 45 and txt.startswith("Oxygen Add-ons"): continue
            spans = []
            for s in ln["spans"]:
                k = kind(s); t = s["text"]
                if k == "xref":
                    t = XREF.sub("", t); k = "n"
                    if not t.strip(): continue
                if not t: continue
                c = pymupdf.Point((s["bbox"][0] + s["bbox"][2]) / 2, (s["bbox"][1] + s["bbox"][3]) / 2)
                lk = None
                for r, l in links:
                    if c in r:
                        lk = ("u", l["uri"]) if l["kind"] == 2 else ("g", l["page"], l["to"].y); break
                spans.append(dict(t=t, k=k, link=lk, x=s["bbox"][0]))
            if not spans: continue
            f = ln["spans"][0]
            lines.append(dict(typ="line", x0=bb[0], x1=bb[2], y0=bb[1], y1=bb[3], size=f["size"], color=f["color"], spans=spans,
                              text="".join(s["t"] for s in spans), page=pn,
                              allbold=all(s["k"] in ("b", "code") for s in spans) and any(s["k"] == "b" for s in spans), allcode=all(s["k"] == "code" for s in spans)))
    lines.sort(key=lambda L: (L["y0"], L["x0"]))
    merged = []
    for L in lines:
        for M in merged:
            if abs((M["y0"] + M["y1"]) / 2 - (L["y0"] + L["y1"]) / 2) < 3 and (0 <= L["x0"] - M["x1"] < 40 or 0 <= M["x0"] - L["x1"] < 40):
                M["spans"] = sorted(M["spans"] + L["spans"], key=lambda q: q["x"])
                M["x0"] = min(M["x0"], L["x0"]); M["x1"] = max(M["x1"], L["x1"])
                M["y0"] = min(M["y0"], L["y0"]); M["y1"] = max(M["y1"], L["y1"]); break
        else:
            merged.append(L)
    lines = merged
    for L in lines:
        L["text"] = "".join(s["t"] for s in L["spans"])
        L["allbold"] = all(s["k"] in ("b", "code") for s in L["spans"]) and any(s["k"] == "b" for s in L["spans"])
        L["allcode"] = all(s["k"] == "code" for s in L["spans"])
    items = list(lines)
    k = 0
    for bb in imgs:
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        if w < 2 or h < 2: continue
        if w < 30 and h < 30 and in_tab(bb): continue
        k += 1
        cy = (bb[1] + bb[3]) / 2
        host = None
        if w < 30 and h < 30:
            best = 99
            for L in lines:
                dy = abs(cy - (L["y0"] + L["y1"]) / 2)
                if dy <= (L["y1"] - L["y0"]) / 2 + 4 and L["x0"] - 32 <= bb[0] <= L["x1"] + 32 and dy < best: host, best = L, dy
        if host:
            src = save_clip(page, bb, 192, f"p{pn+1}-{k}.png")
            sp = dict(t="", k="img", link=None, x=bb[0], src=src)
            i = 0
            while i < len(host["spans"]) and host["spans"][i]["x"] < bb[0]: i += 1
            host["spans"].insert(i, sp)
            host["x0"] = min(host["x0"], bb[0]); host["x1"] = max(host["x1"], bb[2])
        else:
            src = save_clip(page, bb, 144, f"p{pn+1}-{k}.png")
            items.append(dict(typ="fig", x0=bb[0], y0=bb[1], y1=bb[3], src=src, page=pn))
    for tb in tabs:
        try:
            items.append(dict(typ="table", x0=tb.bbox[0], y0=tb.bbox[1], y1=tb.bbox[3], rows=[[cell_html(page, pn, c, links) for c in r.cells] for r in tb.rows], page=pn))
        except Exception as e:
            print("table extract err", pn + 1, e, file=sys.stderr)
    items.sort(key=lambda i: (round(i["y0"]), i["x0"]))
    # notes: the PDF draws each one as a tinted rectangle with a vector icon
    draws = page.get_drawings()
    last_note = None
    page_bottom = max([L["y1"] for L in lines], default=0)
    for nr in sorted([x for x in draws if x["type"] == "f" and x.get("fill") and 200 < x["rect"].width < 560 and 20 < x["rect"].height < 700
                      and (x.get("fill_opacity") is None or x["fill_opacity"] < 0.5)], key=lambda x: x["rect"].y0):
        r = nr["rect"]; er = pymupdf.Rect(r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1)
        inside = [i for i in items if pymupdf.Point((i["x0"] + i.get("x1", i["x0"])) / 2, (i["y0"] + i["y1"]) / 2) in er]
        ls = [i for i in inside if i["typ"] == "line"]
        if not ls or any("note" in i for i in inside): continue
        first = min(ls, key=lambda i: i["y0"]); t = first["text"].strip()
        std = first["allbold"] and t.endswith(":") and t[:-1].lower() in LABELS
        if r.y0 < 75 and PREV_NOTE[0] and not std:
            nid = PREV_NOTE[0]          # unlabeled box at the top of a page: a note continued from the previous page
        elif first["allbold"] and t.endswith(":"):
            nid = (pn, round(r.y0)); typ = re.sub(r"[^a-z0-9]+", "_", t[:-1].lower()).strip("_")
            NOTE_TYPES.add(typ)
            if typ not in NOTE_ICONS:
                ic = [x["rect"] for x in draws if x["type"] == "f" and x["rect"].width < 30 and x["rect"].height < 30 and x["rect"] in er]
                if ic:
                    u = ic[0]
                    for q in ic[1:]: u |= q
                    pm = page.get_pixmap(clip=pymupdf.Rect(u.x0 - 1, u.y0 - 1, u.x1 + 1, u.y1 + 1), dpi=192, alpha=False)
                    pm.save(f"{OUT}/img/note-{typ}.png"); NOTE_ICONS.add(typ)
        else:
            continue
        for i in inside: i["note"] = nid
        last_note = (nid, r.y1)
    PREV_NOTE[0] = last_note[0] if last_note and last_note[1] >= page_bottom - 6 else None
    # light grey stroked frames (the "Install" button): mark what they enclose
    hs = [x["rect"] for x in draws if x["type"] == "s" and x.get("color") and len(x["color"]) == 3
          and all(abs(c - 0.796) < 0.02 for c in x["color"]) and (x.get("width") or 0) > 2 and x["rect"].height < 1]
    for ha in hs:
        for hb in hs:
            if hb.y0 - ha.y0 > 8 and abs(ha.x0 - hb.x0) < 3 and abs(ha.x1 - hb.x1) < 3:
                fr = pymupdf.Rect(ha.x0 - 2, ha.y0 - 2, ha.x1 + 2, hb.y0 + 2)
                for i in items:
                    if pymupdf.Point((i["x0"] + i.get("x1", i["x0"])) / 2, (i["y0"] + i["y1"]) / 2) in fr: i["frame"] = True
    # code runs
    for i, L in enumerate(items):
        if L["typ"] != "line" or not L["allcode"]: L["code"] = False; continue
        prev = items[i - 1] if i else None
        nxt = items[i + 1] if i + 1 < len(items) else None
        near = lambda a, b: a and b and a["typ"] == "line" and a.get("allcode") and abs(a["y0"] - b["y0"]) < 14
        L["code"] = bool(near(prev, L) or near(nxt, L) or
                         ((not prev or prev["typ"] != "line" or L["y0"] - prev["y0"] > 23) and (not nxt or nxt["typ"] != "line" or nxt["y0"] - L["y0"] > 23)))
    return items


def clean(t): return t.replace("\xad ", "").replace("\xad", "")


def inline(spans):
    out, cur = [], None
    def close():
        nonlocal cur
        if cur: out.append("</a>"); cur = None
    for sp in spans:
        if sp["link"] != cur:
            close()
            if sp["link"]:
                cur = sp["link"]
                out.append(f'<a href="@@{cur[1]}|{cur[2]:.1f}@@">' if cur[0] == "g" else f'<a href="{E(cur[1])}" target="_blank" rel="noopener">')
        t = clean(sp["t"])
        if sp["k"] == "img":
            out.append(f'<img class="image inline-icon" src="@@IMG{sp["src"]}@@" alt="">'); continue
        m = re.match(r"(\s*)(.*?)(\s*)$", t, re.S)
        a, mid, z = m.groups()
        mid = E(mid)
        if mid and sp["k"] == "b": mid = f'<span class="uicontrol">{mid}</span>'
        elif mid and sp["k"] == "code": mid = f'<code class="codeph">{mid}</code>'
        out.append(E(a) + mid + E(z))
    close()
    h = "".join(out)
    h = h.replace("</code><code class=\"codeph\">", "")
    h = re.sub(r"  +", " ", h)
    h = re.sub(r"\s*See #unique_\d+\s*(\(on page\s*\d*\s*\))?\s*\.?", "", h)
    h = re.sub(r"\s*\(on page\s*\d*\s*\)", "", h)
    h = re.sub(r"\s+</a>", "</a> ", h)
    return re.sub(r"\s+([.,;:!?])(?=\s|<|$)", r"\1", h)


def para_html(lines):
    seq = []
    for i, L in enumerate(lines):
        if i:
            prev = seq[-1]["t"] if seq else ""
            if not (prev.endswith("-") or prev.endswith("/") or prev.endswith("\xad")): seq.append(dict(t=" ", k="n", link=None))
        seq.extend(L["spans"])
    return inline(seq)


def cell(c):
    t = re.sub(r"\s+", " ", clean((c or "").replace("\n", " "))).strip()
    t = re.sub(r"\s*\(on page\s*\d*\s*\)?", "", t)
    if t.startswith("•"):
        return '<ul class="ul">' + "".join(f'<li class="li">{E(p.strip())}</li>' for p in t.split("•") if p.strip()) + "</ul>"
    return E(t)


def li_html(blocks, ordered):
    """Bullet items hold their text directly (as in the live site), so there is no paragraph gap between them.
    Ordered items keep their <p> so steps stay spaced out. A lone first paragraph is only unwrapped when no
    other paragraph follows it, because its text would otherwise run into the next paragraph."""
    if (not ordered and blocks and blocks[0].startswith('<p class="p">') and blocks[0].endswith("</p>")
            and blocks[0].count("<p") == 1 and not any(b.startswith("<p ") for b in blocks[1:])):
        blocks = [blocks[0][len('<p class="p">'):-len("</p>")]] + blocks[1:]
    return '<li class="li">' + "".join(blocks) + "</li>"


class Builder:
    def __init__(s):
        s.cur = None; s.ei = 0; s.tbl = None; s.note = None; s.base = None; s.reset()

    def reset(s):
        s.lists, s.para, s.pre = [], None, None

    def target(s):
        return s.lists[-1]["items"][-1] if s.lists else s.base

    def close_list(s):
        L = s.lists.pop()
        tag = "ol" if L["ord"] else "ul"
        st = f' start="{L["start"]}"' if L["ord"] and L["start"] != 1 else ""
        s.target().append(f'<{tag} class="{tag}"{st}>' + "".join(li_html(it, L["ord"]) for it in L["items"]) + f"</{tag}>")

    def flush_para(s):
        if s.para:
            ph = para_html(s.para["lines"])
            cap = s.para["lines"][0]["allbold"] and re.match(r"Figure \d+", s.para["lines"][0]["text"].strip())
            cls = "figcap" if cap else ("p boxed" if s.para.get("frame") else "p")
            s.target().append(f'<p class="{cls}">{ph}</p>'); s.para = None

    def end_pre(s):
        if s.pre:
            xs = min(l["x0"] for l in s.pre["lines"])
            txt = "\n".join(" " * round((l["x0"] - xs) / 4.8) + l["text"].strip() for l in s.pre["lines"])
            s.target().append(f'<pre class="pre codeblock">{E(txt)}</pre>'); s.pre = None

    def start_note(s, L, nid):
        t = L["text"].strip() if L["typ"] == "line" else ""
        lab = L["typ"] == "line" and L["allbold"] and t.endswith(":")
        label = t if lab else "Note:"
        s.end_pre(); s.flush_para(); s.place_ok(L["x0"] - 1)
        saved = (s.lists, s.para, s.pre, s.base)
        s.lists, s.para, s.pre, s.base = [], None, None, []
        s.note = dict(id=nid, label=label, type=re.sub(r"[^a-z0-9]+", "_", label.rstrip(":").lower()).strip("_"), saved=saved)
        return lab

    def end_note(s):
        n = s.note
        if not n: return
        s.end_pre(); s.flush_para()
        while s.lists: s.close_list()
        body = "".join(s.base)
        s.lists, s.para, s.pre, s.base = n["saved"]; s.note = None
        s.target().append(f'<div class="- topic/note note note_{n["type"]}"><span class="note__title">{E(n["label"])}</span>'
                          f'<div class="note__message">{body}</div></div>')

    def flush_tbl(s):
        if not s.tbl: return
        head, rows, x0 = s.tbl; s.tbl = None
        h = "<div class=\"table-container\"><table class=\"table frame-all\"><thead><tr>" + "".join(f"<th>{c}</th>" for c in head) + "</tr></thead><tbody>"
        h += "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table></div>"
        s.add_block(x0, h)

    def finish(s):
        s.flush_tbl(); s.end_note()
        s.end_pre(); s.flush_para()
        while s.lists: s.close_list()
        s.reset()

    def start_node(s, level, title, page, y):
        s.finish()
        n = Node(level, title, page, y); nodes.append(n); s.cur = n; s.base = n.body

    def place_ok(s, x0):
        while s.lists and x0 < s.lists[-1]["tx"] - 4: s.close_list()

    def add_block(s, x0, htmlstr):
        s.end_pre(); s.flush_para(); s.place_ok(x0); s.target().append(htmlstr)

    def line(s, L):
        if L["code"]:
            s.flush_para(); s.place_ok(L["x0"])
            if s.pre and L["y0"] - s.pre["y"] <= 14: s.pre["lines"].append(L); s.pre["y"] = L["y0"]
            else: s.end_pre(); s.pre = dict(lines=[L], y=L["y0"])
            return
        s.end_pre()
        m = MARK.match(L["text"])
        if m:
            s.flush_para()
            mx = L["x0"]
            while s.lists and mx < s.lists[-1]["mx"] - 3: s.close_list()
            ordd = m.group(2) is not None
            top = s.lists[-1] if s.lists else None
            if top and abs(mx - top["mx"]) <= 3 and top["ord"] == ordd: top["items"].append([])
            else:
                if top and abs(mx - top["mx"]) <= 3: s.close_list()
                num = int(m.group(2)[:-1]) if ordd and m.group(2)[:-1].isdigit() else 1
                s.lists.append(dict(ord=ordd, mx=mx, tx=mx + (11 if ordd else 6.5), items=[[]], start=num))
            # strip marker
            need, spans = len(m.group(0)), []
            for sp in L["spans"]:
                if need >= len(sp["t"]) and need > 0: need -= len(sp["t"]); continue
                if need > 0: sp = dict(sp, t=sp["t"][need:]); need = 0
                spans.append(sp)
            L2 = dict(L, spans=spans)
            s.para = dict(lines=[L2], x0=s.lists[-1]["tx"], y=L["y0"]); return
        if s.para and L["y0"] - s.para["y"] <= 21 and abs(L["x0"] - s.para["x0"]) <= 4:
            s.para["lines"].append(L); s.para["y"] = L["y0"]; return
        s.flush_para(); s.place_ok(L["x0"])
        s.para = dict(lines=[L], x0=L["x0"], y=L["y0"], frame=L.get("frame"))

    def section_heading(s, text, size):
        s.end_pre(); s.flush_para()
        while s.lists: s.close_list()
        tag = "h2" if size >= 13.5 else "h3"
        s.base.append(f'<{tag} class="title sectiontitle">{E(text)}</{tag}>')

    def run(s):
        for pn in range(FIRST, LAST + 1):
            items = page_items(pn)
            chap = None
            while s.ei < len(raw) and raw[s.ei][0] == 1 and raw[s.ei][2] == pn:
                chap = raw[s.ei]; s.start_node(1, chap[1], pn, 0); s.ei += 1
            i = 0
            while i < len(items):
                L = items[i]; i += 1
                try:
                    nid = L.get("note")
                    if s.note and (nid is None or nid != s.note["id"]):
                        s.flush_tbl(); s.end_note()
                    if nid is not None and not s.note:
                        s.flush_tbl()
                        if s.start_note(L, nid): continue
                    if L["typ"] == "fig":
                        s.add_block(L["x0"], f'<div class="fignone"><img class="image" src="@@IMG{L["src"]}@@" alt=""></div>'); continue
                    if L["typ"] == "table":
                        rows = L["rows"]
                        if s.tbl and s.tbl[0] == rows[0] and L["y0"] < 75: s.tbl[1].extend(rows[1:])
                        else:
                            s.flush_tbl(); s.tbl = [rows[0], rows[1:], L["x0"]]
                        continue
                    s.flush_tbl()
                    txt = L["text"].strip()
                    if chap and L["size"] >= 19 and (norm(txt) == norm(chap[1]) or re.fullmatch(r"\d+\.", txt)): continue
                    if L["allbold"] and L["size"] >= 9.9 and s.ei < len(raw) and raw[s.ei][0] >= 2:
                        want = norm(raw[s.ei][1]); got = norm(txt); j = i
                        while got != want and want.startswith(got) and j < len(items) and items[j]["typ"] == "line" and items[j]["allbold"] and items[j]["y0"] - items[j - 1]["y0"] < 22:
                            got = norm(got + " " + items[j]["text"]); j += 1
                        if got == want:
                            lv, tt, pg = raw[s.ei]; s.ei += 1; i = j
                            s.start_node(lv, tt, pn, L["y0"]); continue
                    if L["allbold"] and L["size"] >= 11.5 and L["color"] in (0x333333, 2440033) and s.cur:
                        if L["size"] >= 17: print("WARN unmatched big heading p", pn + 1, txt, file=sys.stderr)
                        s.section_heading(txt, L["size"]); continue
                    if s.cur: s.line(L)
                except Exception as e:
                    print("line err p", pn + 1, repr(e), file=sys.stderr)
        s.finish()


B = Builder(); B.run()
print("nodes", len(nodes), "toc entries", len(raw), "matched pointer", B.ei, file=sys.stderr)
if B.ei < len(raw): print("UNMATCHED from:", raw[B.ei], file=sys.stderr)

# ---------------------------------------------------------------- tree + files
stack = []
for n in nodes:
    while stack and stack[-1].level >= n.level: stack.pop()
    n.parent = stack[-1] if stack else None
    if n.parent: n.parent.kids.append(n)
    stack.append(n)
cats = [n for n in nodes if n.level == 1]
for i, c in enumerate(cats): c.file = f"add-ons/{CAT_FILES[i]}.html"


def l2_of(n):
    while n and n.level > 2: n = n.parent
    return n


def built(n):
    if n.level == 1: return True
    t = l2_of(n)
    return t is not None and t.title in BUILD_L2


used = {}
for n in nodes:
    if n.level == 2: n.file = f"add-ons/{slug(n.title)}.html"
    elif n.level == 3: n.file = f"add-ons/{slug(n.parent.title)}/{slug(n.title)}.html"
    if n.level >= 2:
        base = slug(n.title); k = used.get(base, 0); used[base] = k + 1
        n.id = base + (f"-{k}" if k else "")


def page_node(n):
    while n and n.level > 3: n = n.parent
    return n


def rel(a, b): return os.path.relpath(b, os.path.dirname(a) or ".").replace("\\", "/")


hs = sorted(nodes, key=lambda n: (n.page, n.y))


def resolve(page_file, pg, y):
    t = None
    for n in hs:
        if (n.page, n.y) <= (pg, y + 25): t = n
        else: break
    if not t or not built(t): return None
    pn = page_node(t)
    if not pn or not pn.file: return None
    url = rel(page_file, pn.file)
    if t.level >= 4: url += "#" + t.id
    return url


def fix_links(h, page_file):
    def g(m):
        pg, y = m.group(1).split("|"); u = resolve(page_file, int(pg), float(y))
        return f'<a href="{u}">' if u else '<a class="pending">'
    h = re.sub(r'<a href="@@(.*?)@@">', g, h)
    return re.sub(r"@@IMG(.*?)@@", lambda m: rel(page_file, m.group(1)), h)


def plain(h): return html.unescape(re.sub(r"<[^>]+>", "", h)).strip()


def shortdesc(n):
    for b in n.body:
        if b.startswith('<p class="p">'): return plain(b)
    return ""


# ---------------------------------------------------------------- templates
def head(pf, title, cls):
    css = "".join(f'<link rel="stylesheet" href="{rel(pf, "css/" + c)}">' for c in
                  ["bootstrap.css", "main.css", "oxygen-theme.css", "oxygen.css", "notes.css", "addons.css", "extra.css"])
    return (f'<!DOCTYPE html><html lang="en" dir="ltr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">'
            f'<title>{E(title)}</title><link rel="preconnect" href="https://fonts.googleapis.com">'
            f'<link href="https://fonts.googleapis.com/css2?family=Roboto:wght@100;300;400;700&display=swap" rel="stylesheet">{css}</head>'
            f'<body class="{cls}"><a class="visually-hidden-focusable" href="#wh_topic_body">Jump to main content</a>')


def header(pf):
    menu = "".join(f'<li><span class="topicref"><span class="title"><a href="{rel(pf, c.file)}">{E(c.title)}</a></span></span></li>' for c in cats[1:])
    return (f'<header class="navbar navbar-dark navbar-expand-md wh_header"><div class="container-fluid"><div class="wh_header_flex_container navbar-nav navbar-expand-md flex-wrap">'
            f'<div class="wh_logo_and_publication_title_container"><div class="wh_logo_and_publication_title">'
            f'<a href="{rel(pf, "index.html")}" class="navbar-brand wh_logo"><span class="oxy-logo"><svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true"><circle cx="16" cy="16" r="14" fill="none" stroke="#fff" stroke-width="3"/><circle cx="16" cy="16" r="5" fill="#fff"/></svg> Addons</span></a>'
            f'<div class="wh_publication_title"><a href="{rel(pf, "index.html")}"><span class="booktitle"><span class="ph mainbooktitle">Oxygen Add-ons</span></span></a></div></div>'
            f'<button type="button" class="navbar-toggler wh_toggle_button" aria-label="Toggle navigation" data-toggle-target="wh_top_menu_and_indexterms_link"><span class="navbar-toggler-icon"></span></button></div>'
            f'<div class="wh_top_menu_and_indexterms_link collapse navbar-collapse" id="wh_top_menu_and_indexterms_link"><nav class="wh_top_menu" role="navigation"><ul class="navbar-nav nav-list">{menu}</ul></nav>'
            f'<div class="wh_indexterms_link"><a href="#" title="Index"><span>Index</span></a></div></div></div></div></header>')


SEARCH = '<form id="searchForm" class="navbar-form" onsubmit="return false"><div role="search" class="d-flex"><input type="search" class="wh_search_textfield form-control" placeholder="Search" aria-label="Search" disabled title="Search is not implemented yet"><button class="wh_search_button" type="button" disabled aria-label="Search"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#fff" stroke-width="2"><circle cx="6.5" cy="6.5" r="5"/><path d="M10.5 10.5 15 15"/></svg></button></div></form>'


def footer(pf):
    return ('<footer class="navbar-fixed-bottom wh_footer"><div class="container"><div class="row"><div class="col-sm-8 text-start" id="copy">'
            '<p>© 2002-2026 SyncRO Soft SRL. All rights reserved.</p></div></div></div></footer><script src="' + rel(pf, "js/site.js") + '"></script></body></html>')


def toc_html(pf, cur):
    anc = set(); t = cur
    while t: anc.add(id(t)); t = t.parent
    def li(n, ch=""):
        cls = "active" if id(n) in anc else ""
        a = f'<a href="{rel(pf, n.file)}">{E(n.title)}</a>' if n.file and built(n) else f'<span class="pending" title="Not converted yet">{E(n.title)}</span>'
        return f'<li class="{cls}"><span class="topicref"><span class="title">{a}</span></span>{ch}</li>'
    def sub(n):
        if id(n) not in anc or not n.kids: return ""
        ks = [k for k in n.kids if k.level <= 3]
        return "<ul>" + "".join(li(k, sub(k)) for k in ks) + "</ul>" if ks else ""
    return '<ul>' + "".join(li(c, sub(c)) for c in cats) + "</ul>"


def crumbs(pf, n):
    chain = []
    t = n
    while t and t.level <= 3: chain.append(t); t = t.parent
    chain.reverse()
    h = f'<li><span class="home"><a href="{rel(pf, "index.html")}">Home</a></span></li>'
    for i, c in enumerate(chain):
        h += f'<li class="active">{E(c.title)}</li>' if i == len(chain) - 1 else f'<li><a href="{rel(pf, c.file)}">{E(c.title)}</a></li>'
    return f'<nav class="wh_breadcrumb" aria-label="Breadcrumb"><ol class="d-print-none">{h}</ol></nav>'


BLOCK = set("html head body header nav div section article main aside footer ul ol li p h1 h2 h3 h4 h5 h6 table thead tbody tfoot tr td th blockquote dl dt dd figure figcaption form details summary title meta link".split())
VOID = {"meta", "link", "br", "hr", "img"}
RAW = ("pre", "script", "style")

def pretty(html):
    """Indent block-level markup one element per line; inline content, <pre>, <script> and <style> stay untouched."""
    toks = re.findall(r"<!DOCTYPE[^>]*>|<!--.*?-->|<(?:pre|script|style)\b.*?</(?:pre|script|style)>|<ul class=.navbar-nav nav-list.>.*?</ul>|<ol class=.d-print-none.>.*?</ol>|</?[a-zA-Z][^>]*>|[^<]+", html, re.S | re.I)
    out, line, depth, prev, ind = [], "", 0, None, 0   # prev: 'open' | 'close' | 'inline'
    def emit():
        nonlocal line
        if line.strip(): out.append("  " * max(ind, 0) + line.strip())
        line = ""
    for t in toks:
        m = re.match(r"<(/?)([a-zA-Z0-9]+)", t)
        raw = re.match(r"<(pre|script|style)\b|<ul class=.navbar-nav nav-list.>|<ol class=.d-print-none.>", t, re.I)
        if raw:
            emit(); out.append("  " * depth + t); prev = "close"; continue
        if not m:
            if t.startswith("<!DOCTYPE") or t.startswith("<!--"):
                emit(); out.append(t); prev = "close"
            else:
                if not line: ind = depth
                line += t; prev = "inline"
            continue
        closing, name = m.group(1) == "/", m.group(2).lower()
        if name not in BLOCK:
            if not line: ind = depth
            line += t; prev = "inline"; continue
        if closing:
            if prev == "close": emit()
            depth -= 1
            if not line: ind = depth
            line += t; prev = "close"
            if name in ("li", "p", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "dt", "title", "summary") : emit()
            else: emit()
        else:
            if prev in ("open", "close") or line.strip(): emit()
            ind = depth
            line += t
            if name in VOID: emit(); prev = "close"
            else: depth += 1; prev = "open"
    emit()
    return "\n".join(out) + "\n"

def write(pf, content):
    p = f"{OUT}/{pf}"; os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(pretty(fix_links(content, pf)))


order = [n for n in nodes if n.level in (1, 2, 3) and built(n) and n.file]


def topic_page(n, pf=None):
    pf = n.file
    body = "".join(n.body)
    # nested headings (level>=4) become sections
    sub_toc = []
    full = ""
    for t in [n] + descend(n):
        if t is n:
            full += "".join(t.body)
        else:
            tag = f"h{min(t.level - 2, 5)}"
            full += f'<section id="{t.id}" class="section"><{tag} class="title sectiontitle">{E(t.title)}</{tag}>{"".join(t.body)}</section>'
            if t.level == 4: sub_toc.append(t)
    kids = [k for k in n.kids if k.level <= 3]
    if kids:
        items = ""
        for k in kids:
            a = f'<a href="{rel(pf, k.file)}">{E(k.title)}</a>' if k.file and built(k) else f'<span class="pending">{E(k.title)}</span>'
            d = shortdesc(k)
            items += f'<li class="ulchildlink"><strong>{a}</strong>' + (f'<div class="desc">{E(d)}</div>' if d and n.level == 1 else "") + "</li>"
        full += f'<nav role="navigation" class="wh_child_links"><ul class="ullinks">{items}</ul></nav>'
    i = order.index(n) if n in order else -1
    nav = ""
    if i > 0: nav += f'<span class="navprev"><a href="{rel(pf, order[i-1].file)}" title="Previous topic" class="oxy-icon oxy-icon-arrow-left"></a></span>'
    if 0 <= i < len(order) - 1: nav += f'<span class="navnext"><a href="{rel(pf, order[i+1].file)}" title="Next topic" class="oxy-icon oxy-icon-arrow-right"></a></span>'
    topic = ""
    if sub_toc:
        topic = ('<div class="col-lg-2 d-none d-lg-block"><nav id="wh_topic_toc" role="navigation" class="wh_topic_toc"><div class="wh_topic_label">On this page</div><ul>'
                 + "".join(f'<li><a href="#{t.id}">{E(t.title)}</a></li>' for t in sub_toc) + "</ul></nav></div>")
    main_cols = "col-lg-7" if sub_toc else "col-lg-9"
    h = head(pf, n.title + " | Oxygen Add-ons", "wh_topic_page frmBody") + header(pf)
    h += ('<div class="wh_search_input navbar-form">' + SEARCH + '</div>'
          '<div class="container-fluid" id="wh_topic_body"><div class="row">'
          f'<div class="col-lg-3 col-md-4 col-sm-12" id="wh_publication_toc"><nav class="wh_publication_toc" role="navigation" aria-label="Table of Contents">{toc_html(pf, n)}</nav></div>'
          f'<div class="{main_cols} col-md-8 col-sm-12"><div class="wh_content_area"><div class="wh_tools d-flex justify-content-between">{crumbs(pf, n)}'
          f'<div class="wh_right_tools"><div class="wh_navigation_links">{nav}</div></div></div>'
          f'<div class="wh_topic_content body"><main role="main"><article class="- topic/topic topic nested0" role="article"><h1 class="title topictitle1">{E(n.title)}</h1><div class="body">{full}</div></article></main></div></div></div>'
          f'{topic}</div></div>')
    write(pf, h + footer(pf))


def descend(n):
    out = []
    for k in n.kids:
        if k.level >= 4: out += [k] + descend(k)
    return out


for n in order: topic_page(n)

# ---------------------------------------------------------------- landing
pf = "index.html"
vid = "".join(f'<div class="video_element vcontent"><div class="square"><a href="{u}" target="_blank" rel="noopener"><div class="vd_decoration"></div><span class="duration">{d}</span></a></div>'
              f'<div class="vd_title"><a href="{u}" target="_blank" rel="noopener">{E(t)}</a></div></div>' for d, t, u in VIDEOS)
tiles = ""
for c in cats[1:]:
    tiles += (f'<div class="col-lg-4 col-md-6 col-sm-12"><div class="wh_tile" data-id="{slug(c.title)}"><div><div class="wh_tile_title"><a href="{rel(pf, c.file)}">{E(c.title)}</a></div>'
              f'<div class="wh_tile_shortdesc">{E(CAT_DESC[c.title])}</div></div></div></div>')
h = head(pf, "Oxygen Add-ons", "wh_main_page frmBody") + header(pf)
h += ('<div class="wh_search_input navbar-form"><div class="container"><div id="ug-editor-name">Oxygen Add-ons</div>' + SEARCH + '</div></div>'
      f'<div id="ug-video"><div class="container"><h1 class="container_title">Video Tutorials</h1><div class="d-flex justify-content-around flex-wrap">{vid}</div></div></div>'
      f'<div class="wh_content_area container-fluid"><div class="wh_tiles"><div class="row">{tiles}</div>'
      f'<p class="about-link"><a href="{rel(pf, cats[0].file)}">About installing add-ons</a></p></div></div>')
write(pf, h + footer(pf))

# ---------------------------------------------------------------- assets
os.makedirs(OUT + "/css", exist_ok=True); os.makedirs(OUT + "/js", exist_ok=True)
for f in ["bootstrap.css", "main.css", "oxygen-theme.css", "oxygen.css", "notes.css", "addons.css"]:
    s = open(f"{UP}/{f}").read()
    if f == "oxygen.css": s = re.sub(r"@font-face\s*\{[^}]*\}", "", s)
    if f == "addons.css": s = s.replace('url("/img/', 'url("../img/')
    open(f"{OUT}/css/{f}", "w").write(s)
extra = open(f"{UP}/inline-stylesheet-10").read()
import glob as _g
USED_NOTE_TYPES = set(re.findall(r'note note_(\w+)"', "".join(open(f, encoding="utf-8").read() for f in _g.glob(OUT + "/**/*.html", recursive=True))))
for _t in sorted(NOTE_ICONS - USED_NOTE_TYPES): os.path.exists(f"{OUT}/img/note-{_t}.png") and os.remove(f"{OUT}/img/note-{_t}.png")
icon_css = "".join(f"div.note.note_{t} {{ background-image: url(../img/note-{t if t in NOTE_ICONS else 'note'}.png); background-size: 1.6em auto; }}\n" for t in sorted(NOTE_TYPES & USED_NOTE_TYPES))
open(f"{OUT}/css/extra.css", "w").write(open("/home/claude/extra.css").read() + "\n/* note icons cropped from the PDF */\n" + icon_css + "\n/* from the site's inline stylesheet */\n" + extra)
shutil.copy("/home/claude/site.js", OUT + "/js/site.js")
print("pages written:", len(order) + 1, file=sys.stderr)
