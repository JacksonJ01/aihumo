from pathlib import Path
import re, html
from html.parser import HTMLParser
import os

job = Path(
    os.environ.get("AIHUMO_AUDIT_OUTPUT", "AiHuMoPipeline/reports/featureAudit")
).resolve()
job.mkdir(parents=True, exist_ok=True)
folder = job


def inline(s):
    t = html.escape(s)
    t = re.sub(r"\x60([^\x60]+)\x60", r"<code>\1</code>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"\[([^\]]+)\]\(([\w.]+)\)", r'<a href="\2">\1</a>', t)


def section(filename, key):
    rows = (folder / filename).read_text(encoding="utf-8-sig").splitlines()
    out = []
    toc = []
    active = ""

    def change(tag):
        nonlocal active
        if tag != active:
            if active:
                out.append("</" + active + ">")
            if tag:
                out.append("<" + tag + ">")
            active = tag

    for line in rows:
        if line.startswith(chr(96) * 3):
            change("" if active == "pre" else "pre")
            continue
        if active == "pre":
            out.append(html.escape(line) + "\n")
            continue
        if line.startswith("|"):
            head = active != "table"
            change("table")
            if re.fullmatch(r"[- :|]+", line):
                continue
            cell = "th" if head else "td"
            out.append(
                "<tr>"
                + "".join(
                    "<" + cell + ">" + inline(v.strip()) + "</" + cell + ">"
                    for v in line.strip("|").split("|")
                )
                + "</tr>"
            )
        elif line.startswith("- ") or re.match(r"^\d+\. ", line):
            change("ul" if line[0] == "-" else "ol")
            out.append("<li>" + inline(line.split(" ", 1)[1]) + "</li>")
        else:
            change("")
            if not line.strip():
                continue
            if line.startswith("#"):
                level = len(line.split(" ", 1)[0])
                title = inline(line.split(" ", 1)[1])
                mark = key if level == 1 else key + str(len(toc) + 1)
                if level == 1:
                    out.append('<h1 id="' + mark + '">' + title + "</h1>")
                else:
                    toc.append(
                        '<a class="l'
                        + str(level)
                        + '" href="#'
                        + mark
                        + '">'
                        + title
                        + "</a>"
                    )
                    out.append(
                        "<h"
                        + str(level)
                        + ' id="'
                        + mark
                        + '">'
                        + title
                        + "</h"
                        + str(level)
                        + ">"
                    )
            else:
                out.append("<p>" + inline(line) + "</p>")
    change("")
    return "".join(toc), "".join(out)


import json, subprocess


def load(name):
    return json.loads((folder / (name + ".json")).read_text())


files = [
    s.name[: -len("Summary.json")]
    for s in sorted(folder.glob("Recording*Summary.json"))
    if re.fullmatch(r"Recording[0-9]+Summary.json", s.name)
]
if not files:
    raise SystemExit("Run AuditFeatures.py before Report.py.")
allrows = 0
report = "# Motion feature audit\n\n## Saved measurements\nMatching the implementation checks consistency. It cannot establish physical accuracy.\n\n|Table|Frames|Fields|Checked|Mismatches|\n|---|---|---|---|---|\n"
for k in files:
    meta = load(k + "Summary")
    allrows += meta["rows"]
    report += f"|{k}|{meta['rows']}|{meta['count']}|{meta['columnsChecked']}|{meta['mismatches']}|\n"
report += "\n## Uneven frame spacing\nFor a position of 1 + t squared, acceleration should be 2. The reference uses the spacing between adjacent velocity interval midpoints.\n"
if (folder / "ControlResults.json").exists():
    result = load("ControlResults")["irregularQuadratic"]
    report += f"\nCurrent output {result['actual']}. Midpoint reference {result['midpoint']}.\n"
folder.joinpath("Findings.md").write_text(report, encoding="utf-8")
toc, body = section("Findings.md", "a")
series = load("SignalStudy")["interval"]
charts = ""
for label, k, unit, color in [
    ("Distance", "q", "m", "#087e85"),
    ("Opening / closing rate", "v", "m/s", "#4564bd"),
    ("Separation acceleration", "a", "m/s²", "#ac452b"),
]:
    data = series[k]
    assert len(data) == 91
    lo, hi = min(min(data), 0), max(data)

    def y(v):
        return round(87 - 80 * (v - lo) / (hi - lo), 3)

    line = " ".join(str(8 * i) + "," + str(y(x)) for i, x in enumerate(data))
    charts += f'''<div class="row"><b>{label}</b><span><output id="{k}">{data[0]:+.3f}</output> {unit}</span></div>
    <svg viewBox="0 0 720 94" role="img" aria-label="{label} across 91 frames"><path d="M0 {y(0)} H720" stroke="#a1b7bd" stroke-dasharray="5 4"/><polyline points="{line}" fill="none" stroke="{color}" stroke-width="2.4" stroke-linejoin="round"/><path class="cursor" d="M0 1 V94" stroke="#152c40" stroke-width="2"/></svg>'''
js = """const s=SERIES,slider=document.querySelector('input');function paint(){
const i=+slider.value;document.getElementById('num').textContent=i+s.first;
for(const k of ['q','v','a']) document.getElementById(k).textContent=s[k][i].toFixed(3);
document.querySelectorAll('.cursor').forEach(el=>el.setAttribute('transform','translate('+8*i+' 0)'))}
slider.addEventListener('input',paint);paint();""".replace(
    "SERIES", json.dumps(series, allow_nan=False).replace("<", r"\u003c")
)
subprocess.run(["node", "--check", "-"], input=js, text=True, check=True)
test = (
    """const sliderStub={value:0,addEventListener:()=>{}},labels={};const document={querySelector:()=>sliderStub,querySelectorAll:()=>[],getElementById:(id)=>labels[id]??={}};"""
    + js
    + """for (let i=0;i<=90;i++){sliderStub.value=i;paint();if(labels.num.textContent!==i+s.first||labels.q.textContent!==s.q[i].toFixed(3))throw Error('frame');}"""
)
subprocess.run(["node", "-"], input=test, text=True, check=True)
hero = f"""<section><div class="tag">WORKOUT EXAMPLE &nbsp; / &nbsp; FRAME <span id="num">{series["first"]}</span></div><h2>Left shoulder to left wrist</h2>
<p>Move the slider to compare all three measurements at the same frame. Negative rate means the wrist is getting closer to the shoulder. Dashed lines mark zero. Each trace has its own vertical scale.</p>
{charts}<input type="range" aria-label="Video frame offset" min="0" max="90" value="0"><div class="row"><span>Frame {series["first"]}</span><span>Frame {series["last"]}</span></div>
<small>Model-estimated 3D positions. This 91-frame interval had the largest separation range among the tested high-visibility windows. It has no exercise label here.</small></section>"""
style = """*{box-sizing:border-box}body{margin:0;background:#f3f6f8;color:#193144;font:16px/1.56 'Segoe UI',sans-serif}main{display:grid;grid-template-columns:240px minmax(0,850px);max-width:1090px;margin:auto}nav{position:sticky;top:0;height:100vh;overflow:auto;padding:42px 15px}a{color:#006f76}nav a{display:block;text-decoration:none;padding:6px 0;font-size:14px}nav a:hover{text-decoration:underline}article{background:white;padding:32px 42px}h1,h2{letter-spacing:-.03em;line-height:1.14}h1{font-size:38px;margin-top:8px}h2{margin-top:40px}section{border:1px solid #b7d4d8;padding:22px;background:#f7fbfc;border-radius:15px;margin:26px 0}section h2{margin:8px 0}.row{display:flex;justify-content:space-between;font-size:14px;gap:8px}.tag,nav strong{letter-spacing:.11em;font-weight:700;font-size:12px;color:#08767b}svg,input{width:100%;display:block;margin:9px 0 15px}input{accent-color:#007379}output{font:600 16px monospace}small{display:block;margin-top:14px;color:#496577}table{width:100%;border-collapse:collapse;font-size:14px}th,td{border-bottom:1px solid #d0e0e4;text-align:right;padding:8px}th:first-child,td:first-child{text-align:left}th{background:#e5f1f2}li{margin-bottom:10px}li::marker{color:#08767b}h2:target{background:#dcf6f1}@media(max-width:820px){main{display:block}nav{height:auto;position:static;padding:12px}nav a{display:inline-block;padding:3px 9px}article{padding:16px}table{font-size:12px}td,th{padding:4px}section{padding:12px}h1{font-size:30px}}@media print{nav,input{display:none}main{display:block}section,table{break-inside:avoid}article{padding:0}body{font-size:10pt}}"""
links = "".join('<a href="' + k + 'Columns.csv">' + k + " CSV</a>" for k in files)
body = body.replace('<h2 id="a1">', hero + '<h2 id="a1">')
doc = (
    '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AIHuMo | Feature audit</title><style>'
    + style
    + "</style><main><nav><strong>AIHUMO / AUDIT</strong>"
    + toc
    + "<hr><strong>FEATURE INVENTORY</strong>"
    + links
    + '<a href="Findings.md">Markdown</a></nav><article>'
    + body
    + "</article></main><script>"
    + js
    + "</script></html>"
)
HTMLParser().feed(doc)
assert (
    doc.count("<table>") == 1 and doc.count("<svg") == 3 and doc.count('id="num"') == 1
)
for href in re.findall('href="([^"]+)"', doc):
    assert (
        ('id="' + href[1:] + '"' in doc)
        if href.startswith("#")
        else (folder / href).is_file()
    )
file = folder / "FeatureAudit.html"
file.write_text(doc, encoding="utf-8")
assert file.read_text(encoding="utf-8") == doc
print(file, len(doc), allrows, "rows")
