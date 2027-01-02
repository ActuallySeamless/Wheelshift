import {published, readWheel, diff} from "./wheels.mjs";

export const PAGE_SIZE = 300;

export function paginate(items, page = 1, pageSize = PAGE_SIZE) {
  const total = items.length;
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const current = Math.min(Math.max(1, Math.trunc(page) || 1), pages);
  const startIndex = (current - 1) * pageSize;
  const slice = items.slice(startIndex, startIndex + pageSize);
  return {
    page: current,
    pages,
    total,
    start: total ? startIndex + 1 : 0,
    end: startIndex + slice.length,
    slice,
  };
}

export function comparisonExport(before,after,rows) {
  return {project:before.name,before:{version:before.version,size:before.size},after:{version:after.version,size:after.size},size_delta:after.size-before.size,changes:rows.map(([kind,detail])=>({kind,detail}))};
}
export function formatCount(view) {
  if (!view.total) return "Showing 0 of 0 matches";
  const range = `Showing ${view.start}–${view.end} of ${view.total} matches`;
  return view.pages > 1 ? `${range} (page ${view.page} of ${view.pages})` : range;
}

if (typeof document !== "undefined") {
  const byId = id => document.getElementById(id);
  const form = byId("compare"), status=byId("status"), results=byId("results");
  let rows=[], page=1, comparison=null;
  function render() {
    const filter=byId("search").value.toLowerCase();
    byId("clearFilter").hidden = !filter;
    const visible=rows.filter(row=>row.join(" ").toLowerCase().includes(filter));
    const view=paginate(visible, page);
    page=view.page;
    const fragment=document.createDocumentFragment();
    for (const [kind, detail] of view.slice) {
      const row=document.createElement("tr");
      for (const text of [kind,detail]) {
        const cell=document.createElement("td");
        cell.textContent=text;
        row.append(cell);
      }
      fragment.append(row);
    }
    byId("changes").replaceChildren(fragment);
    byId("count").textContent=formatCount(view);
    const pager=byId("pager");
    if (pager) {
      pager.hidden=view.pages<=1;
      byId("prevPage").disabled=view.page<=1;
      byId("nextPage").disabled=view.page>=view.pages;
      byId("pageInfo").textContent=`Page ${view.page} of ${view.pages}`;
    }
  }

  byId("exportJson")?.addEventListener("click",() => {
    if(!comparison) return;
    const url=URL.createObjectURL(new Blob([JSON.stringify(comparison,null,2)+"\n"],{type:"application/json"}));
    const link=document.createElement("a");
    link.href=url;
    link.download=`${comparison.project}-${comparison.before.version}-to-${comparison.after.version}.json`;
    link.click();
    setTimeout(()=>URL.revokeObjectURL(url), 0);
  });
  byId("search").addEventListener("input", () => { page=1; render(); });
  byId("clearFilter")?.addEventListener("click", () => { byId("search").value = ""; page = 1; render(); byId("search").focus(); });
  byId("prevPage")?.addEventListener("click", () => { if (page > 1) { page--; render(); } });
  byId("nextPage")?.addEventListener("click", () => { page++; render(); });
  function switchMode() {
    const local=byId("local").checked;
    byId("remoteFields").hidden=byId("remoteFields").disabled=local;
    byId("files").hidden=byId("files").disabled=!local;
    byId("localCommand").hidden=!local;
    byId("copyStatus").textContent="";
    results.hidden=true;
    status.textContent="";
  }
  byId("source").addEventListener("change",switchMode);
  switchMode();
  byId("copyLocal").addEventListener("click",async()=>{
    const feedback=byId("copyStatus");
    const code=byId("localCli");
    const command=code.textContent.trim();
    if(navigator.clipboard?.writeText){
      try{
        await navigator.clipboard.writeText(command);
        feedback.textContent="Copied. Replace the placeholder paths with your local wheels.";
        return;
      }catch{}
    }
    const range=document.createRange();
    range.selectNodeContents(code);
    const selection=window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);
    feedback.textContent="The command is selected. Press Ctrl+C, or Cmd+C on macOS, to copy it.";
  });
  async function localFile(input, side) {
    const file=byId(input).files[0];
    if(!file || file.size>33554432) throw Error(`${side}: Choose a wheel up to 32 MiB.`);
    let buffer;
    try {
      buffer=await file.arrayBuffer();
    } catch {
      // A system read error may include the local path.
      throw Error(`${side}: Could not read the selected file.`);
    }
    try {
      return await readWheel(buffer);
    } catch(error) {
      throw Error(`${side}: ${error.message}`);
    }
  }
  form.addEventListener("submit",async event=>{
    event.preventDefault();
    results.hidden=true;
    byId("run").disabled=true;
    status.textContent="Reading wheel metadata…";
    try {
      const project=byId("project").value.trim();
      const [a,b]=await Promise.all(byId("local").checked ?
        [localFile("oldFile","Before"),localFile("newFile","After")] :
        [published(project,byId("old").value.trim()),published(project,byId("new").value.trim())]);
      rows=diff(a,b); comparison=comparisonExport(a,b,rows);
      status.textContent=a.name+"  "+a.version+" → "+b.version+"  ·  "+(b.size>=a.size?"+":"")+(b.size-a.size).toLocaleString()+" B  ·  "+rows.length+" changes";
      byId("search").value="";
      page=1;
      render();
      results.hidden=false;
    } catch(error) {
      status.textContent=error.message+" Check the inputs or try the command line.";
    } finally {
      byId("run").disabled=false;
    }
  });
}
