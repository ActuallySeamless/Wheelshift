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
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(report.project)} · Wheelshift</title>
<style>
body{{margin:6vh auto;padding:0 5%;max-width:1080px;color:#152941;background:#fafbf9;font:17px/1.5 system-ui}}
header{{font:bold 14px monospace;letter-spacing:.12em;color:#006950}}
h1{{font-size:clamp(2rem,6vw,4rem);margin:18px 0 0;overflow-wrap:anywhere}}
p{{color:#465a73}} input,select{{border:1px solid #94a7af;border-radius:6px;padding:10px;font:inherit;max-width:100%;box-sizing:border-box}}
table{{width:100%;text-align:left;border-collapse:collapse;margin-top:20px;table-layout:fixed}}
td,th{{border-bottom:1px solid #cad7df;padding:14px 5px;overflow-wrap:anywhere}}th:first-child{{width:19%}}th:nth-child(2){{width:31%}}
td{{font:15px/1.5 monospace}}td:first-child{{color:#006950;font-weight:bold}}
[data-level=review] td:first-child{{color:#ac440b}}footer{{margin-top:20px}}
</style>
<header>◈ WHEELSHIFT / RELEASE REPORT</header>
<h1>{escape(report.project)}</h1>
<p>{escape(report.before)} → {escape(report.after)} · {report.size_delta:+,} B · {count} to review</p>
<input type="search" aria-label="Search changes" placeholder="Search changes">
<select aria-label="Severity"><option value="">All changes</option><option>review</option><option>info</option></select>
<table><thead><tr><th>Level</th><th>Change</th><th>Detail</th></tr></thead><tbody>{rows}</tbody></table>
<footer aria-live="polite"></footer>
<script>
const query=document.querySelector('input'), level=document.querySelector('select');
function filter(){{
 let visible=0;
 for(const row of document.querySelectorAll('tbody tr')){{
  row.hidden=!!((level.value && level.value!==row.dataset.level) ||
   !row.textContent.toLowerCase().includes(query.value.toLowerCase()));
  if(!row.hidden) visible++;
 }}
 document.querySelector('footer').textContent=visible+' of {len(report.changes)} changes shown';
}}
query.oninput=level.onchange=filter;
filter();
</script></html>"""
