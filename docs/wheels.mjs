// Read the ZIP directory and decompress only the METADATA member.
const decoder = new TextDecoder("utf-8", {fatal:true});
const MAX = 32 * 1024 * 1024;
const normalize = x => x.toLowerCase().replace(/[-_.]+/g, "-");

async function bounded(stream, limit) {
  const reader = stream.getReader(), chunks = [];
  let total = 0;
  while (true) {
    const {value, done} = await reader.read();
    if (done) break;
    total += value.length;
    if (total > limit) {
      await reader.cancel();
      throw Error("File exceeds the browser size limit. Try the CLI.");
    }
    chunks.push(value);
  }
  return new Blob(chunks).arrayBuffer();
}

async function fetchBytes(url, limit) {
  const response = await fetch(url, {credentials:"omit", redirect:"error", signal:AbortSignal.timeout(30000)});
  if (!response.ok) throw Error("PyPI returned HTTP " + response.status + ". Check the package and version.");
  return bounded(response.body, limit);
}

export async function published(project, version) {
  if (!/^[a-z0-9][a-z0-9._-]*$/i.test(project) || !/^[a-z0-9._+!-]*$/i.test(version))
    throw Error("Enter a valid PyPI name and version.");
  const suffix = !version || version === "latest" ? "" : "/" + encodeURIComponent(version);
  const index = JSON.parse(decoder.decode(await fetchBytes("https://pypi.org/pypi/" + normalize(project) + suffix + "/json",MAX)));
  const item = index.urls.find(x => !x.yanked && x.packagetype === "bdist_wheel" && /-py(?:2\.)?3-none-any\.whl$/.test(x.filename));
  if (!item) throw Error("No universal Python 3 wheel for " + index.info.version + ". Try local files or the CLI.");
  if (new URL(item.url).origin !== "https://files.pythonhosted.org" || item.size > MAX)
    throw Error("Unsupported download or wheel larger than 32 MiB.");
  const data = await fetchBytes(item.url, item.size);
  const digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", data)), b=>b.toString(16).padStart(2,"0")).join("");
  if (digest !== item.digests.sha256 || data.byteLength !== item.size) throw Error("PyPI checksum mismatch.");
  const wheel = await readWheel(data);
  if (normalize(project) !== wheel.name) throw Error("Unexpected project in wheel.");
  return wheel;
}

export async function readWheel(buffer) {
  if (buffer.byteLength > MAX) throw Error("Use the CLI for wheels over 32 MiB.");
  const view = new DataView(buffer), u16 = i=>view.getUint16(i,true), u32 = i=>view.getUint32(i,true);
  const files = new Map();
  let end = buffer.byteLength - 22, size = 0, metadata;
  while (end >= Math.max(0, buffer.byteLength-65557) && (u32(end)!==0x06054b50 || end+22+u16(end+20)!==buffer.byteLength)) end--;
  if (end<0 || u32(end)!==0x06054b50 || u16(end+10)>20000) throw Error("Unsupported ZIP directory.");
  let pos = u32(end+16);
  for (let i=0; i<u16(end+10); i++) {
    if (u32(pos)!==0x02014b50) throw Error("Invalid wheel directory.");
    const name = decoder.decode(new Uint8Array(buffer,pos+46,u16(pos+28)));
    const bytes = u32(pos+24), crc = u32(pos+16);
    if (/^[^/]+\.dist-info\/METADATA$/.test(name)) {
      if (metadata || bytes>4194304) throw Error("Duplicate or oversized metadata.");
      const local=u32(pos+42), method=u16(pos+10);
      if (u32(local)!==0x04034b50 || ![0,8].includes(method)) throw Error("Unsupported metadata encoding.");
      const start=local+30+u16(local+26)+u16(local+28);
      const raw=buffer.slice(start,start+u32(pos+20));
      const decoded=method===0 ? raw : await bounded(new Blob([raw]).stream().pipeThrough(new DecompressionStream("deflate-raw")),bytes);
      if (decoded.byteLength!==bytes) throw Error("Invalid metadata size.");
      metadata=decoder.decode(decoded).split(/\r?\n\r?\n/)[0].replace(/\r?\n[ \t]+/g," ");
    } else if (!name.endsWith("/") && !/^[^/]+\.dist-info\//.test(name)) {
      const path=name.replace(/^[^/]+\.data\//,".data/");
      if (files.has(path)) throw Error("Duplicate wheel path.");
      files.set(path, bytes+"/"+crc);
      size+=bytes;
    }
    pos+=46+u16(pos+28)+u16(pos+30)+u16(pos+32);
  }
  if (!metadata) throw Error("No wheel metadata found.");
  const values=key=>metadata.split(/\r?\n/).filter(line=>line.toLowerCase().startsWith(key+":")).map(line=>line.slice(key.length+1).trim());
  if (!values("name")[0] || !values("version")[0]) throw Error("Incomplete package metadata.");
  return {name:normalize(values("name")[0]), version:values("version")[0], python:values("requires-python")[0] || "unspecified", deps:new Set(values("requires-dist")), files, size};
}

export function diff(a,b) {
  if (a.name!==b.name) throw Error("Choose two wheels from the same project.");
  const rows=[];
  if (a.python!==b.python) rows.push(["Python changed",a.python+" → "+b.python]);
  for(const dep of a.deps) if(!b.deps.has(dep)) rows.push(["Requirement removed",dep]);
  for(const dep of b.deps) if(!a.deps.has(dep)) rows.push(["Requirement added",dep]);
  for(const [path,value] of a.files) {
    if (!b.files.has(path)) rows.push(["File removed",path]);
    else if (b.files.get(path)!==value) rows.push(["File changed",path]);
  }
  for(const path of b.files.keys()) if(!a.files.has(path)) rows.push(["File added",path]);
  return rows;
}
