import {published, readWheel, diff} from "./wheels.mjs";

const byId = id => document.getElementById(id);
const form = byId("compare"), status=byId("status"), results=byId("results");
let rows=[];
function render() {
  const filter=byId("search").value.toLowerCase();
  const visible=rows.filter(row=>row.join(" ").toLowerCase().includes(filter));
  const fragment=document.createDocumentFragment();
  for (const [kind, detail] of visible.slice(0,300)) {
    const row=document.createElement("tr");
    for (const text of [kind,detail]) {
      const cell=document.createElement("td");
      cell.textContent=text;
      row.append(cell);
    }
    fragment.append(row);
  }
  byId("changes").replaceChildren(fragment);
  byId("count").textContent="Showing "+Math.min(visible.length,300)+" of "+visible.length+" matches";
}

byId("search").addEventListener("input", render);
function switchMode() {
  const local=byId("local").checked;
  byId("remoteFields").hidden=byId("remoteFields").disabled=local;
  byId("files").hidden=byId("files").disabled=!local;
  results.hidden=true;
  status.textContent="";
}
byId("source").addEventListener("change",switchMode);
switchMode();
async function localFile(input) {
  const file=byId(input).files[0];
  if(!file || file.size>33554432) throw Error("Choose a wheel up to 32 MiB.");
  return readWheel(await file.arrayBuffer());
}
form.addEventListener("submit",async event=>{
  event.preventDefault();
  results.hidden=true;
  byId("run").disabled=true;
  status.textContent="Reading wheel metadata…";
  try {
    const project=byId("project").value.trim();
    const [a,b]=await Promise.all(byId("local").checked ?
      [localFile("oldFile"),localFile("newFile")] :
      [published(project,byId("old").value.trim()),published(project,byId("new").value.trim())]);
    rows=diff(a,b);
    status.textContent=a.name+"  "+a.version+" → "+b.version+"  ·  "+(b.size>=a.size?"+":"")+(b.size-a.size).toLocaleString()+" B  ·  "+rows.length+" changes";
    byId("search").value="";
    render();
    results.hidden=false;
  } catch(error) {
    status.textContent=error.message+" Check the inputs or try the command line.";
  } finally {
    byId("run").disabled=false;
  }
});
