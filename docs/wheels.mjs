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

const SPEC_CLAUSE = /^(?:===|~=|==|!=|<=|>=|<|>)\s*[^\s,;()]+$/;

function splitMarker(line) {
  let quote = "";
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (quote) {
      if (ch === quote) quote = "";
    } else if (ch === "'" || ch === '"') {
      quote = ch;
    } else if (ch === ";") {
      return [line.slice(0, i), line.slice(i + 1)];
    }
  }
  return [line, ""];
}

function normalizeMarker(marker) {
  const parts = [];
  let i = 0;
  while (i < marker.length) {
    const ch = marker[i];
    if (ch === "'" || ch === '"') {
      let j = i + 1;
      while (j < marker.length && marker[j] !== ch) j++;
      if (j < marker.length) j++;
      parts.push(marker.slice(i, j));
      i = j;
    } else {
      let j = i;
      while (j < marker.length && marker[j] !== "'" && marker[j] !== '"') j++;
      const chunk = marker
        .slice(i, j)
        .replace(/\s+/g, " ")
        .replace(/\s*(===|~=|==|!=|<=|>=|<|>)\s*/g, " $1 ")
        .replace(/\(\s+/g, "(")
        .replace(/\s+\)/g, ")");
      parts.push(chunk);
      i = j;
    }
  }
  return parts.join("").replace(/^\s+|\s+$/g, "");
}

/**
 * Conservatively normalize whitespace and legacy specifier parentheses in a
 * Requires-Dist line while preserving quoted marker strings and direct URLs.
 * Callers should still display the raw line to reviewers.
 */
export function normalizeDependency(line) {
  const trimmed = line.trim();
  const directUrl = /^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(?:\[\s*([^\]]*?)\s*\])?\s*@\s*(\S+)([\s\S]*)$/.exec(trimmed);
  if (directUrl) {
    const name = directUrl[1];
    const extras = directUrl[2] !== undefined ? `[${directUrl[2].replace(/\s*,\s*/g, ",")}]` : "";
    const url = directUrl[3];
    const rest = directUrl[4].trim();
    let rawMarker = "";
    if (rest) {
      if (!rest.startsWith(";")) return trimmed;
      rawMarker = rest.slice(1);
      if (!rawMarker.trim()) return trimmed;
    }
    const normalizedHead = `${name}${extras} @ ${url}`;
    const marker = rawMarker ? normalizeMarker(rawMarker) : "";
    return marker ? `${normalizedHead}; ${marker}` : normalizedHead;
  }
  const [rawHead, rawMarker] = splitMarker(trimmed);
  const head = rawHead.trim();
  let normalizedHead;
  const match = /^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(?:\[\s*([^\]]*?)\s*\])?\s*(.*)$/.exec(head);
  if (!match) {
    normalizedHead = head.replace(/\s+/g, " ");
  } else {
    const name = match[1];
    const extras = match[2] !== undefined ? `[${match[2].replace(/\s*,\s*/g, ",")}]` : "";
    let spec = match[3].trim();
    if (spec.startsWith("(") && spec.endsWith(")") && !spec.slice(1, -1).includes("(") && !spec.slice(1, -1).includes(")")) {
      spec = spec.slice(1, -1).trim();
    }
    if (spec) {
      const clauses = spec.split(",").map(part => part.trim()).filter(Boolean);
      if (clauses.length > 0 && clauses.every(part => SPEC_CLAUSE.test(part))) {
        spec = clauses.map(part => part.replace(/\s+/g, "")).sort().join(",");
      } else {
        spec = spec.replace(/\s+/g, " ");
      }
    }
    normalizedHead = `${name}${extras}${spec}`;
  }
  const marker = rawMarker ? normalizeMarker(rawMarker) : "";
  return marker ? `${normalizedHead}; ${marker}` : normalizedHead;
}

function dependencyMap(deps) {
  const map = new Map();
  for (const dep of deps) map.set(normalizeDependency(dep), dep);
  return map;
}

export function diff(a,b) {
  if (a.name!==b.name) throw Error("Choose two wheels from the same project.");
  const rows=[];
  if (a.python!==b.python) rows.push(["Python changed",a.python+" → "+b.python]);
  const oldDeps = dependencyMap(a.deps), newDeps = dependencyMap(b.deps);
  for(const [key,raw] of oldDeps) if(!newDeps.has(key)) rows.push(["Requirement removed",raw]);
  for(const [key,raw] of newDeps) if(!oldDeps.has(key)) rows.push(["Requirement added",raw]);
  for(const [path,value] of a.files) {
    if (!b.files.has(path)) rows.push(["File removed",path]);
    else if (b.files.get(path)!==value) rows.push(["File changed",path]);
  }
  for(const path of b.files.keys()) if(!a.files.has(path)) rows.push(["File added",path]);
  return rows;
}
