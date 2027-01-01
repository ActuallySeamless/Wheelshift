"""Standalone reports. Wheel-controlled data is always HTML escaped."""

from html import escape

from .core import Report


def html_report(report: Report) -> str:
    rows = "".join(
        f'<tr data-level="{escape(c.severity)}"><td>{escape(c.severity)}</td>'
        f"<td>{escape(c.kind)}</td><td>{escape(c.detail)}</td></tr>"
        for c in report.changes
    )
    count = sum(c.severity == "review" for c in report.changes)
    total = len(report.changes)
    empty = (
        "No changes match the filters. Choose Reset filters to show all changes."
        if total
        else "No changes detected between these wheels."
    )
    initial = f"{total} of {total} changes shown."
    if not total:
        initial += " " + empty
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(report.project)} · Wheelshift</title>
<style>
body{{margin:6vh auto;padding:0 5%;max-width:1080px;color:#152941;background:#fafbf9;font:17px/1.5 system-ui}}
header{{font:bold 14px monospace;letter-spacing:.12em;color:#006950}}
h1{{font-size:clamp(2rem,6vw,4rem);margin:18px 0 0;overflow-wrap:anywhere}}
p{{color:#465a73}} input,select,button{{border:1px solid #94a7af;border-radius:6px;padding:10px;font:inherit;max-width:100%;box-sizing:border-box}}
button{{background:#fff;color:#152941;cursor:pointer}}button:hover{{background:#eef5f2}}
input:focus-visible,select:focus-visible,button:focus-visible{{outline:2px solid #006950;outline-offset:2px}}
.controls{{display:flex;flex-wrap:wrap;gap:8px;align-items:center}}
table{{width:100%;text-align:left;border-collapse:collapse;margin-top:20px;table-layout:fixed}}
td,th{{border-bottom:1px solid #cad7df;padding:14px 5px;overflow-wrap:anywhere}}th:first-child{{width:19%}}th:nth-child(2){{width:31%}}
td{{font:15px/1.5 monospace}}td:first-child{{color:#006950;font-weight:bold}}
[data-level=review] td:first-child{{color:#ac440b}}footer{{margin-top:20px}}
</style>
<header>◈ WHEELSHIFT / RELEASE REPORT</header>
<h1>{escape(report.project)}</h1>
<p>{escape(report.before)} → {escape(report.after)} · {report.size_delta:+,} B · {count} to review</p>
<div class="controls">
<input type="search" aria-label="Search changes" placeholder="Search changes">
<select aria-label="Severity"><option value="">All changes</option><option>review</option><option>info</option></select>
<button type="button" id="reset" aria-label="Reset search and severity filters">Reset filters</button><button type="button" id="download-csv">Download CSV</button><button type="button" id="download-json">Download JSON</button>
</div>
<table><thead><tr><th>Level</th><th>Change</th><th>Detail</th></tr></thead><tbody>{rows}</tbody></table>
<footer aria-live="polite">{initial}</footer>
<script>
const query=document.querySelector('input'), level=document.querySelector('select'), reset=document.getElementById('reset');
function filter(){{
 let visible=0;
 for(const row of document.querySelectorAll('tbody tr')){{
  row.hidden=!!((level.value && level.value!==row.dataset.level) ||
   !row.textContent.toLowerCase().includes(query.value.toLowerCase()));
  if(!row.hidden) visible++;
 }}
 const count=visible+' of {total} changes shown.';
 document.querySelector('footer').textContent=visible ? count : count+' {empty}';
}}
query.oninput=level.onchange=filter; function visibleRows(){{return [...document.querySelectorAll('tbody tr')].filter(r=>!r.hidden).map(r=>[...r.cells].map(c=>c.textContent))}} function save(name,type,text){{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{{type}}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),0)}} const csvCell=v=>'"'+v.replaceAll('"','""')+'"'; document.getElementById('download-csv').onclick=()=>{{const rows=[['Level','Change','Detail'],...visibleRows()];save('wheelshift-comparison.csv','text/csv',rows.map(r=>r.map(csvCell).join(',')).join(String.fromCharCode(10))+String.fromCharCode(10))}}; document.getElementById('download-json').onclick=()=>{{const rows=visibleRows().map(([level,change,detail])=>({{level,change,detail}}));save('wheelshift-comparison.json','application/json',JSON.stringify(rows,null,2)+String.fromCharCode(10))}};
reset.onclick=()=>{{query.value='';level.value='';filter();query.focus();}};
filter();
</script></html>"""
