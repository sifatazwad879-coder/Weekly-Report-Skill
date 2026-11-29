"""Build the EverAI / Candy.ai weekly report (HTML + PDF + DOCX) from one content.json.

Usage:
  python3 build_report.py WEEK_DIR [--prev-peers PREV_CSV]

WEEK_DIR must contain:
  content.json   the week's written content (schema: see RUNBOOK.md / examples)
  peers.csv      output of fetch_peers.py for this week (optional but expected)
Writes into WEEK_DIR:
  report.html, EverAI_CandyAI_Weekly_Report_<YYYY>-W<WW>.pdf / .docx
The PDF is rendered by render_pdf.js (Playwright). Content flows across pages,
so the length of the news section never overflows a page.
"""
import csv, html, json, os, statistics, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
wk = Path(sys.argv[1]).resolve()
prev_csv = None
if "--prev-peers" in sys.argv:
    prev_csv = Path(sys.argv[sys.argv.index("--prev-peers") + 1])

C = json.load(open(wk / "content.json"))
cfg = json.load(open(ROOT / "config.json"))
stem = f"EverAI_CandyAI_Weekly_Report_{C['year']}-W{C['week']:02d}"
E = html.escape

# ------------------------------------------------------------------ peers
def load_peers(path):
    if not path or not Path(path).exists():
        return []
    out = []
    for r in csv.DictReader(open(path)):
        for k in ("close", "chg_1w_pct", "pct_below_high", "high_52w"):
            try:
                r[k] = float(r[k])
            except (TypeError, ValueError, KeyError):
                r[k] = None
        out.append(r)
    return out

peers = load_peers(wk / "peers.csv")
prev = {r["ticker"]: r for r in load_peers(prev_csv)}
groups = list(cfg["peer_groups"].keys())
def med(vals):
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else None
gmed = {}
for g in groups:
    rs = [r for r in peers if r["group"] == g and r.get("status") == "ok"]
    pb = [prev[r["ticker"]]["pct_below_high"] for r in rs if r["ticker"] in prev]
    gmed[g] = dict(below=med([r["pct_below_high"] for r in rs]), chg=med([r["chg_1w_pct"] for r in rs]),
                   below_prev=med(pb) if pb else None, n=len(rs))
ok_peers = [r for r in peers if r.get("status") == "ok"]
basket = dict(below=med([r["pct_below_high"] for r in ok_peers]), chg=med([r["chg_1w_pct"] for r in ok_peers]))
peer_asof = max((r["last_trade_date"] for r in ok_peers), default="n/a")

SHORT = {"Content & interactive entertainment": "Content & entertainment", "Consumer internet platforms": "Consumer internet",
         "AI compute, devices & XR": "AI compute & XR"}

def pct(v, signed=False):
    return "–" if v is None else (f"{v:+.1f}%" if signed else f"{v:.0f}%")

# ------------------------------------------------------------------ chips / marks
GOOD = {"ahead", "on track", "as expected", "in place", "high", "done", "improved", "up"}
WARN = {"watch", "announced", "partial", "med", "in progress", "mixed"}
BAD = {"behind", "low", "long-dated", "at risk", "worse", "down"}
def chip_kind(s):
    k = s.strip().lower()
    if k in GOOD or k.startswith("ahead") or k.startswith("on track") or k.startswith("improv"): return "hi"
    if k in WARN or k.startswith("watch") or k.startswith("in progress"): return "md"
    if k in BAD or k.startswith("behind") or k.startswith("at risk"): return "lo"
    return "na"
CHIP_DOCX = {"hi": ("0B5D17", "E2F3E4"), "md": ("7A5300", "FFF1CF"), "lo": ("9B1C1C", "FBE1E1"), "na": ("3C4660", "E9ECF2")}
MARK = {"up": ("▲", "up", "006C10"), "flat": ("►", "fl", "7A5A00"), "down": ("▼", "dn", "C0302F")}

# ================================================================== HTML / PDF
def chip(s):
    return f'<span class="chip c-{chip_kind(s)}">{E(s)}</span>'
def mark_html(m):
    sym, cls, _ = MARK.get(m, MARK["flat"]); return f'<span class="{cls}">{sym}</span>'
def lead_p(item, mark=False):
    m = mark_html(item.get("mark", "flat")) + " " if mark else ""
    return f'<p>{m}<b>{E(item.get("lead", ""))}</b>{E(item.get("text", ""))}</p>'

h = []
a = h.append
a(f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><title>EverAI Weekly Status</title>
<style>{open(ROOT / "templates" / "style.css").read()}
@page {{ size: A4; margin: 15mm 12mm 14mm 16mm; }}
.flow {{ padding: 0; }}
.bar, h3, .fig .ft {{ break-after: avoid; }}
tr, .phase, .note, li {{ break-inside: avoid; }}
.news td:first-child {{ white-space: nowrap; }}
.news a {{ color: var(--blue); text-decoration: none; word-break: break-all; }}
</style></head><body><div class="flow">''')
a(f'''<div class="hdr"><div class="brand">WEEKLY COMPANY MONITOR<small>Private company status report · Weekly edition</small></div>
<div class="date">{E(C["report_date_long"])}<br><b>Week {C["week"]}</b> · w/e {E(C["week_ending_short"])}</div></div>
<div class="cols"><div>
<div class="co">{E(cfg["company"])}<small>Private | Consumer AI · AI companionship (18+) | 100% remote</small></div>
<h1>Weekly Status Report</h1><div class="sub">{E(C["subtitle"])}</div>
<div class="bar">Salient Points</div>''')
a("".join(f'<p><b>{E(s["lead"])}</b> {E(s["text"])}</p>' for s in C["salient"]))
a('<div class="bar">Our Verdict</div>' + "".join(lead_p(v) for v in C["verdict"]))
a('<div class="bar">Themes</div><ol class="theme">' +
  "".join(f'<li>{mark_html(t["mark"])} <b>{E(t["lead"])}</b> {E(t["text"])}</li>' for t in C["themes"]) + "</ol></div>")
# sidebar
a(f'''<div class="side"><div class="call"><div class="lbl">Operating outlook <b>{E(C["outlook"])}</b></div>
<div class="tp">{E(C.get("outlook_note", ""))}</div></div>
<div class="box"><div class="bt">STATUS STATISTICS</div><div class="bb"><table class="kv">''' +
  "".join(f'<tr><td>{E(k["metric"])}</td><td class="n"><b>{E(k["value"])}</b> · {E(k.get("change", "–"))}</td></tr>' for k in C["stats"]) +
  '</table><div class="small" style="margin-top:3px">Value · change vs last week ("–" = no new data).</div></div></div>')
a('<div class="box"><div class="bt">PEER PULSE (LIVE) — MEDIAN</div><div class="bb"><table class="kv">'
  '<tr><td><i>Group</i></td><td class="n"><i>1-wk</i></td><td class="n"><i>vs high</i></td></tr>' +
  "".join(f'<tr><td>{E(SHORT.get(g, g))}</td><td class="n">{pct(gmed[g]["chg"], True)}</td><td class="n">-{pct(gmed[g]["below"])}</td></tr>' for g in groups) +
  f'<tr><td><b>{len(ok_peers)}-stock basket</b></td><td class="n"><b>{pct(basket["chg"], True)}</b></td><td class="n"><b>-{pct(basket["below"])}</b></td></tr>'
  f'</table><div class="small" style="margin-top:3px">Yahoo Finance, closes to {E(peer_asof)}.</div></div></div></div></div>')

# KPI table
a('<div class="fig"><div class="ft">FIG 1: Company KPI dashboard</div><table class="tbl"><tr><th>Metric</th>'
  f'<th>Week {C["week"]}</th><th>Week {C["week"] - 1}</th><th>Change w/w</th><th>Status</th><th>Source</th></tr>' +
  "".join(f'<tr><td>{E(k["metric"])}</td><td>{E(k["this_week"])}</td><td>{E(k["last_week"])}</td><td>{E(k["change"])}</td>'
          f'<td>{chip(k["status"])}</td><td>{E(k.get("source", ""))}</td></tr>' for k in C["kpis"]) +
  f'</table><div class="src">{E(C.get("kpi_note", ""))}</div></div>')

# News
a('<div class="bar">This Week: News &amp; Developments</div>')
if C["news"]:
    a('<table class="tbl news"><tr><th style="width:13%">Date</th><th></th><th>What happened · why it matters</th><th style="width:22%">Source</th></tr>' +
      "".join(f'<tr><td>{E(n["date"])}</td><td>{mark_html(n.get("mark", "flat"))}</td><td><b>{E(n["headline"])}</b><br>{E(n["summary"])}</td>'
              f'<td>{E(n["source_name"])}<br><a href="{E(n["url"])}">{E(n["url"])}</a></td></tr>' for n in C["news"]) + "</table>")
else:
    a(f'<p>{E(C.get("news_empty_note", "No company-specific news found in the past 7 days."))}</p>')
if C.get("news_search_note"):
    a(f'<div class="src">{E(C["news_search_note"])}</div>')

# Peers
a('<div class="bar">Market Context: Live Peer Basket</div>')
if C.get("peer_commentary"):
    a('<ul class="theme">' + "".join(f'<li>{mark_html(p.get("mark", "flat"))} <b>{E(p["lead"])}</b> {E(p["text"])}</li>' for p in C["peer_commentary"]) + "</ul>")
a('<div class="fig"><div class="ft">FIG 2: Peer group medians</div><table class="tbl"><tr><th>Group</th><th class="n">Names</th>'
  '<th class="n">1-week change</th><th class="n">% below 52w high</th><th class="n">Last week</th></tr>' +
  "".join(f'<tr><td>{E(g)}</td><td class="n">{gmed[g]["n"]}</td><td class="n">{pct(gmed[g]["chg"], True)}</td>'
          f'<td class="n">{pct(gmed[g]["below"])}</td><td class="n">{pct(gmed[g]["below_prev"])}</td></tr>' for g in groups) +
  f'<tr class="grp"><td>Basket</td><td class="n">{len(ok_peers)}</td><td class="n">{pct(basket["chg"], True)}</td><td class="n">{pct(basket["below"])}</td><td></td></tr></table>')
a('<div class="fig"><div class="ft">FIG 3: Peer detail</div><table class="tbl"><tr><th>Company</th><th>Ticker</th><th>Ccy</th>'
  '<th class="n">Close</th><th class="n">1-week</th><th class="n">% below 52w high</th><th>Status</th></tr>')
for g in groups:
    a(f'<tr class="grp"><td colspan="7">{E(g)}</td></tr>')
    for r in [r for r in peers if r["group"] == g]:
        okr = r.get("status") == "ok"
        a(f'<tr><td>{E(r["name"])}</td><td class="tk">{E(r["ticker"])}</td><td>{E(r.get("currency", ""))}</td>'
          f'<td class="n">{f"{r["close"]:,.2f}" if okr else "–"}</td><td class="n">{pct(r["chg_1w_pct"], True) if okr else "–"}</td>'
          f'<td class="n">{pct(r["pct_below_high"]) if okr else "–"}</td><td class="small">{E("ok" if okr else r.get("status", ""))}{(" · " + E(r["note"])) if r.get("note") else ""}</td></tr>')
a('</table><div class="src">Source: Yahoo Finance chart API (split-adjusted daily closes). 1-week = last close vs close 5 sessions earlier. '
  + E(" ".join(cfg.get("peer_notes", []))) + '</div></div>')

# Next steps / risks / watchlist
a('<div class="fig"><div class="ft">FIG 4: Progress on next steps</div><table class="tbl"><tr><th style="width:5%">#</th><th>Action</th><th style="width:10%">Phase</th><th style="width:30%">Status</th></tr>' +
  "".join(f'<tr><td>{s["n"]}</td><td>{E(s["action"])}</td><td>{E(s["phase"])}</td><td>{chip(s["status"])}{(" " + E(s["note"])) if s.get("note") else ""}</td></tr>' for s in C["next_steps"]) +
  "</table></div>")
a('<div class="cols2"><div><h3>Key downside risks</h3><ol>' +
  "".join(f'<li><b>{E(r["lead"])}</b> {E(r["text"])}</li>' for r in C["risks"]) +
  f'</ol></div><div><h3>Watchlist for Week {C["week"] + 1}</h3><ol>' + "".join(f"<li>{E(w)}</li>" for w in C["watchlist"]) + "</ol></div></div>")
a(f'<div class="note"><b>Bottom line.</b> {E(C["bottom_line"])}</div>')
a('<div class="bar lt">SOURCES AND DISCLAIMER</div><ul class="disc">' + "".join(f"<li>{E(s)}</li>" for s in C["sources"]) + "</ul>")
a('<p class="disc">This report is for informational and internal planning purposes only. It is not an investment recommendation and has not been prepared, reviewed or endorsed by EverAI Limited or any company named. EverAI is privately held; its financial statements are not public. Company figures are quoted from the company\'s own materials, cited news, or carried over from the previous edition and labelled as such. Strategic views are the author\'s opinions.</p>')
a("</div></body></html>")
(wk / "report.html").write_text("".join(h))

# ------------------------------------------------------------------ web page (published as the private artifact)
import re
frag = "".join(h[1:-1])
frag = re.sub(r'(<table class="tbl.*?</table>)', r'<div class="tw">\1</div>', frag, flags=re.S)
repo_url = cfg.get("repo_url", "").rstrip("/")
rel = f"everai-weekly/reports/{wk.name}"
dl = (f'<div class="dl"><span>Files for this edition:</span>'
      f'<a href="{repo_url}/blob/main/{rel}/{stem}.pdf">PDF</a>'
      f'<a href="{repo_url}/blob/main/{rel}/{stem}.docx">Word (.docx)</a>'
      f'<a href="{repo_url}/tree/main/everai-weekly/reports">All editions</a></div>') if repo_url else ""
web = (f'<title>EverAI Weekly Monitor</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n'
       '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
       '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;700&display=swap">\n'
       f'<style>{open(ROOT / "templates" / "web.css").read()}</style>\n<div class="wrap">{dl}{frag}</div>\n')
(wk / "web.html").write_text(web)

if C.get("web_only"):
    # archived editions (e.g. the hand-built Week 48): rebuild the web page only, never overwrite their PDF/DOCX
    print("web_only: wrote", wk / "web.html"); sys.exit(0)

hdr = f'<div style="font:7px Helvetica;color:#888;width:100%;padding:0 12mm 0 16mm;display:flex;justify-content:space-between"><span>WEEKLY COMPANY MONITOR · {E(cfg["company"])}</span><span>Week {C["week"]} · w/e {E(C["week_ending_short"])}</span></div>'
ftr = '<div style="font:7px Helvetica;color:#888;width:100%;padding:0 12mm 0 16mm;text-align:right">Page <span class="pageNumber"></span> of <span class="totalPages"></span></div>'
(wk / ".hf.json").write_text(json.dumps({"header": hdr, "footer": ftr}))
subprocess.run(["node", str(HERE / "render_pdf.js"), str(wk / "report.html"), str(wk / f"{stem}.pdf"), str(wk / ".hf.json")], check=True)
os.remove(wk / ".hf.json")

# ================================================================== DOCX
import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor

NAVY, BLUE, INK2, FONT = "1D2B4F", "257DE0", "555555", "Arial"
doc = docx.Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(1.9); sec.top_margin, sec.bottom_margin = Cm(1.6), Cm(1.5)

dd = doc.styles.element.find(qn("w:docDefaults"))
rpr = dd.find(qn("w:rPrDefault")).find(qn("w:rPr")); rf = rpr.find(qn("w:rFonts"))
for k in list(rf.attrib): del rf.attrib[k]
for k in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"): rf.set(qn(k), FONT)
for tag in ("w:sz", "w:szCs"):
    e = rpr.find(qn(tag))
    if e is None: e = OxmlElement(tag); rpr.append(e)
    e.set(qn("w:val"), "19")
ppr_d = dd.find(qn("w:pPrDefault")).find(qn("w:pPr")); sp = ppr_d.find(qn("w:spacing"))
if sp is None: sp = OxmlElement("w:spacing"); ppr_d.append(sp)
for k in list(sp.attrib): del sp.attrib[k]
sp.set(qn("w:before"), "0"); sp.set(qn("w:after"), "80"); sp.set(qn("w:line"), "264"); sp.set(qn("w:lineRule"), "auto")

def style_font(st, size, bold=None, color=None):
    st.font.name = FONT; st.font.size = Pt(size)
    if bold is not None: st.font.bold = bold
    if color: st.font.color.rgb = RGBColor.from_string(color)
    f = st.element.get_or_add_rPr().get_or_add_rFonts()
    for k in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if f.get(qn(k)) is not None: del f.attrib[qn(k)]
    for k in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"): f.set(qn(k), FONT)
style_font(doc.styles["Normal"], 9.5)
npf = doc.styles["Normal"].paragraph_format; npf.space_before, npf.space_after, npf.line_spacing = Pt(0), Pt(4), 1.1
for name, size, color in [("Title", 20, NAVY), ("Heading 1", 10, "FFFFFF"), ("Heading 2", 10.5, NAVY)]:
    st = doc.styles[name]; style_font(st, size, True, color); st.font.italic = False
    st.paragraph_format.space_before = Pt(8 if name != "Title" else 2); st.paragraph_format.space_after = Pt(3)
    st.paragraph_format.keep_with_next = True
tp = doc.styles["Title"].element.get_or_add_pPr()
for b in tp.findall(qn("w:pBdr")): tp.remove(b)
for n in ("List Number", "List Bullet"):
    style_font(doc.styles[n], 9.5); doc.styles[n].paragraph_format.space_after = Pt(2)

def shade(pr, fill):
    s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), fill); pr.append(s)
def run(p, text, bold=False, size=None, color=None, italic=False):
    r = p.add_run(text); r.bold = bold; r.italic = italic
    if size: r.font.size = Pt(size)
    if color: r.font.color.rgb = RGBColor.from_string(color)
    return r
def para(text="", lead=None, size=None, color=None, align=None, after=None, style=None, mark=None):
    p = doc.add_paragraph(style=style)
    if mark:
        sym, _, col = MARK.get(mark, MARK["flat"]); run(p, sym + " ", True, size, col)
    if lead: run(p, lead, True, size, color)
    if text: run(p, text, False, size, color)
    if align is not None: p.alignment = align
    if after is not None: p.paragraph_format.space_after = Pt(after)
    return p
def bar(text):
    p = doc.add_paragraph(text, style="Heading 1"); shade(p._p.get_or_add_pPr(), NAVY); return p
def fig_title(text):
    p = para(lead=text, size=10, color=BLUE, after=3); p.paragraph_format.space_before = Pt(8); p.paragraph_format.keep_with_next = True
def source(text):
    p = para(text, size=7.5, color="777777", after=6); p.runs[0].italic = True

numbering = doc.part.numbering_part.element
_ln = doc.styles["List Number"].element.pPr.numPr.numId.val
ABS = next(n.find(qn("w:abstractNumId")).get(qn("w:val")) for n in numbering.findall(qn("w:num")) if int(n.get(qn("w:numId"))) == int(_ln))
def numbered(items):
    nid = max(int(n.get(qn("w:numId"))) for n in numbering.findall(qn("w:num"))) + 1
    num = OxmlElement("w:num"); num.set(qn("w:numId"), str(nid))
    ab = OxmlElement("w:abstractNumId"); ab.set(qn("w:val"), ABS); num.append(ab)
    ov = OxmlElement("w:lvlOverride"); ov.set(qn("w:ilvl"), "0"); so = OxmlElement("w:startOverride"); so.set(qn("w:val"), "1"); ov.append(so); num.append(ov)
    numbering.append(num)
    for it in items:
        ld = it.get("lead")
        if ld and not ld.endswith(" "): ld += " "
        p = para(it.get("text", ""), lead=ld, style="List Number", mark=it.get("mark"))
        npr = p._p.get_or_add_pPr().get_or_add_numPr(); npr.get_or_add_ilvl().val = 0; npr.get_or_add_numId().val = nid

def table(header, rows, widths, chip_col=None, num_cols=(), group_rows=()):
    t = doc.add_table(rows=1 + len(rows), cols=len(header)); t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    tblPr = t._tbl.tblPr
    bd = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}"); e.set(qn("w:val"), "single" if edge in ("top", "bottom", "insideH") else "nil")
        e.set(qn("w:sz"), "4"); e.set(qn("w:space"), "0"); e.set(qn("w:color"), "D6DAE3"); bd.append(e)
    tblPr.append(bd)
    lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblPr.append(lay)
    for old in tblPr.findall(qn("w:tblW")): tblPr.remove(old)
    tw = OxmlElement("w:tblW"); tw.set(qn("w:w"), str(int(sum(widths) * 567))); tw.set(qn("w:type"), "dxa"); tblPr.append(tw)
    for gc, w in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), widths): gc.set(qn("w:w"), str(int(w * 567)))
    trPr = t.rows[0]._tr.get_or_add_trPr(); th = OxmlElement("w:tblHeader"); th.set(qn("w:val"), "true"); trPr.append(th)
    def put(cell, text, bold=False, color=None, size=8.5, right=False, hl=None):
        cell.text = ""; p = cell.paragraphs[0]; p.paragraph_format.space_after = Pt(0)
        r = run(p, text, bold, size, color)
        if hl: shade(r._r.get_or_add_rPr(), hl)
        if right: p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for i, hd in enumerate(header):
        c = t.rows[0].cells[i]; shade(c._tc.get_or_add_tcPr(), NAVY); put(c, hd, True, "FFFFFF")
    for ri, row in enumerate(rows, 1):
        grp = (ri - 1) in group_rows
        for ci, val in enumerate(row):
            c = t.rows[ri].cells[ci]
            if grp: shade(c._tc.get_or_add_tcPr(), "EEF1F6")
            elif ri % 2 == 0: shade(c._tc.get_or_add_tcPr(), "F5F7FB")
            if ci == chip_col and not grp and val:
                fg, bg = CHIP_DOCX[chip_kind(val)]; put(c, f" {val} ", True, fg, 7.8, hl=bg)
            else:
                put(c, val, grp, NAVY if grp else None, right=ci in num_cols)
    for row in t.rows:
        for ci, w in enumerate(widths): row.cells[ci].width = Cm(w)

# header / footer
hp = sec.header.paragraphs[0]
run(hp, "WEEKLY COMPANY MONITOR", True, 8, NAVY); run(hp, f"   ·   {cfg['company']}   ·   Week {C['week']} · w/e {C['week_ending_short']}", False, 8, INK2)
pb = OxmlElement("w:pBdr"); bt = OxmlElement("w:bottom")
for k, v in (("w:val", "single"), ("w:sz", "8"), ("w:space", "1"), ("w:color", NAVY)): bt.set(qn(k), v)
pb.append(bt); hp._p.get_or_add_pPr().append(pb)
fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
run(fp, "Weekly Company Monitor · Page ", size=7.5, color="888888")
for kind, txt in (("begin", None), (None, "PAGE"), ("end", None)):
    r = run(fp, "", size=7.5, color="888888")
    if kind: f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), kind); r._r.append(f)
    else: it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = txt; r._r.append(it)

# body
para(f"{C['report_date_long']}  ·  Week {C['week']} · w/e {C['week_ending_short']}", size=9, color=INK2, align=WD_ALIGN_PARAGRAPH.RIGHT, after=2)
para(lead=cfg["company"], size=11.5, after=0)
para("Private | Consumer AI · AI companionship (18+) | 100% remote", size=8.5, color=INK2, after=2)
doc.add_paragraph("Weekly Status Report", style="Title")
para(lead=C["subtitle"], size=13, color=BLUE, after=2)
p = para(lead="Operating outlook: ", size=11, after=6); run(p, C["outlook"], True, 13, "006C10"); run(p, f"   ({C.get('outlook_note', '')})", size=9, color=INK2)
bar("Salient Points")
for s in C["salient"]: para(s["text"], lead=s["lead"] + " ", after=2)
bar("Our Verdict")
for v in C["verdict"]: para(v["text"], lead=v["lead"])
bar("Themes"); numbered(C["themes"])
bar("Status Statistics")
table(["Metric", "Value", "Change w/w"], [[k["metric"], k["value"], k.get("change", "–")] for k in C["stats"]], [9.0, 4.6, 3.6], num_cols=(1, 2))
bar("Company KPIs")
fig_title("FIG 1: Company KPI dashboard")
table(["Metric", f"Week {C['week']}", f"Week {C['week'] - 1}", "Change w/w", "Status", "Source"],
      [[k["metric"], k["this_week"], k["last_week"], k["change"], k["status"], k.get("source", "")] for k in C["kpis"]],
      [4.4, 2.3, 2.3, 1.8, 3.4, 3.0], chip_col=4)
if C.get("kpi_note"): source(C["kpi_note"])
bar("This Week: News & Developments")
if C["news"]:
    for n in C["news"]:
        p = para(lead=f"{n['date']} · {n['headline']}", mark=n.get("mark", "flat"), after=1)
        para(n["summary"], after=1)
        p = para(f"Source: {n['source_name']} — {n['url']}", size=7.5, color="777777", after=5)
else:
    para(C.get("news_empty_note", "No company-specific news found in the past 7 days."))
if C.get("news_search_note"): source(C["news_search_note"])
bar("Market Context: Live Peer Basket")
for pc in C.get("peer_commentary", []): para(pc["text"], lead=pc["lead"] + " ", mark=pc.get("mark", "flat"))
fig_title("FIG 2: Peer group medians")
table(["Group", "Names", "1-week change", "% below 52w high", "Last week"],
      [[g, str(gmed[g]["n"]), pct(gmed[g]["chg"], True), pct(gmed[g]["below"]), pct(gmed[g]["below_prev"])] for g in groups] +
      [["Basket", str(len(ok_peers)), pct(basket["chg"], True), pct(basket["below"]), ""]],
      [6.6, 1.6, 2.8, 3.2, 3.0], num_cols=(1, 2, 3, 4), group_rows=(len(groups),))
fig_title("FIG 3: Peer detail")
rows, grp_idx = [], []
for g in groups:
    grp_idx.append(len(rows)); rows.append([g, "", "", "", "", "", ""])
    for r in [r for r in peers if r["group"] == g]:
        okr = r.get("status") == "ok"
        rows.append([r["name"], r["ticker"], r.get("currency", ""), f"{r['close']:,.2f}" if okr else "–",
                     pct(r["chg_1w_pct"], True) if okr else "–", pct(r["pct_below_high"]) if okr else "–",
                     ("ok" if okr else r.get("status", "")) + (f" · {r['note']}" if r.get("note") else "")])
table(["Company", "Ticker", "Ccy", "Close", "1-week", "% below high", "Status"], rows, [4.6, 2.2, 1.2, 2.4, 1.8, 2.2, 3.0],
      num_cols=(3, 4, 5), group_rows=tuple(grp_idx))
source(f"Source: Yahoo Finance chart API (split-adjusted daily closes, to {peer_asof}). " + " ".join(cfg.get("peer_notes", [])))
bar("Progress on Next Steps")
table(["#", "Action", "Phase", "Status"], [[str(s["n"]), s["action"], s["phase"], s["status"]] for s in C["next_steps"]], [0.8, 9.6, 1.6, 5.2], chip_col=3)
doc.add_paragraph("Key downside risks", style="Heading 2"); numbered(C["risks"])
doc.add_paragraph(f"Watchlist for Week {C['week'] + 1}", style="Heading 2"); numbered([{"text": w} for w in C["watchlist"]])
p = para(C["bottom_line"], lead="Bottom line. "); pr = p._p.get_or_add_pPr(); shade(pr, "F5F7FB")
pb = OxmlElement("w:pBdr"); lb = OxmlElement("w:left")
for k, v in (("w:val", "single"), ("w:sz", "18"), ("w:space", "6"), ("w:color", BLUE)): lb.set(qn(k), v)
pb.append(lb); pr.append(pb); p.paragraph_format.space_before = Pt(8)
doc.add_paragraph("Sources and Disclaimer", style="Heading 2")
for s in C["sources"]: para(s, style="List Bullet", size=8)
para("This report is for informational and internal planning purposes only. It is not an investment recommendation and has not been prepared, reviewed or endorsed by EverAI Limited or any company named. EverAI is privately held; its financial statements are not public. Company figures are quoted from the company's own materials, cited news, or carried over from the previous edition and labelled as such. Strategic views are the author's opinions.", size=8, color="444444")
doc.core_properties.title = f"EverAI / Candy.ai Weekly Status Report — Week {C['week']} {C['year']}"
doc.save(wk / f"{stem}.docx")
print("built:", wk / f"{stem}.pdf", "|", wk / f"{stem}.docx")
