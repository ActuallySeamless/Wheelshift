// Run after python examples/demo.py with Node 22+.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {readWheel,diff,normalizeDependency} from "../docs/wheels.mjs";
import {paginate,formatCount,comparisonExport} from "../docs/app.mjs";
const load=async v=>new Blob([await readFile("examples/orchard-"+v+"-py3-none-any.whl")]);
const before=await load("1.0"), after=await load("1.1");
const a=await readWheel(await before.arrayBuffer()), b=await readWheel(await after.arrayBuffer());
assert.equal(b.size-a.size,3);
assert.equal(a.name,"orchard");
assert.deepEqual(diff(a,a),[]);
assert.equal(diff(a,b).length,4);
assert.throws(()=>diff(a,{...b,name:"different"}));
await assert.rejects(readWheel(new ArrayBuffer(20)));

// Submit the same local form again after replacing a bad selection.
{
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, {
      value: "", addEventListener(type, fn) { this[type] = fn; }, replaceChildren() {},
    });
    return elements.get(id);
  }
  const container = () => ({append() {}});
  globalThis.document = {getElementById: element, createElement: container, createDocumentFragment: container};
  try {
    element("local").checked = true;
    await import("../docs/app.mjs?local-form");
    const bad = new Blob(["not a wheel"]);
    async function submit(oldFile, newFile) {
      element("oldFile").files = [oldFile];
      element("newFile").files = [newFile];
      await element("compare").submit({preventDefault() {}});
      assert.equal(element("run").disabled, false);
      return element("status").textContent;
    }
    assert.match(await submit(before, bad), /^After: Unsupported ZIP directory/);
    assert.match(await submit(bad, after), /^Before: Unsupported ZIP directory/);
    assert.match(await submit({size: 33554433}, after), /^Before: .*32 MiB/);
    assert.match(await submit(before, undefined), /^After: .*32 MiB/);
    const unreadable = {size: 1, async arrayBuffer() { throw Error("Cannot read /private/package.whl"); }};
    const message = await submit(before, unreadable);
    assert.match(message, /^After:/);
    assert.doesNotMatch(message, /private|package\.whl/);
    assert.equal(element("results").hidden, true);
    assert.match(await submit(before, after), /^orchard .*4 changes$/);
    assert.equal(element("results").hidden, false);
  } finally {
    delete globalThis.document;
  }
}

// Pagination boundary tests: 0, 300, and 301 matches.
const empty = paginate([], 1);
assert.deepEqual([empty.page, empty.pages, empty.start, empty.end, empty.slice.length], [1, 1, 0, 0, 0]);
assert.equal(formatCount(empty), "Showing 0 of 0 matches");

const exact = paginate(Array.from({length: 300}, (_, i) => ["File added", `f${i}.py`]), 1);
assert.deepEqual([exact.page, exact.pages, exact.start, exact.end, exact.slice.length], [1, 1, 1, 300, 300]);
assert.equal(formatCount(exact), "Showing 1–300 of 300 matches");

const rows301 = Array.from({length: 301}, (_, i) => ["File added", `f${i}.py`]);
const page1 = paginate(rows301, 1);
assert.deepEqual([page1.page, page1.pages, page1.start, page1.end, page1.slice.length], [1, 2, 1, 300, 300]);
assert.equal(formatCount(page1), "Showing 1–300 of 301 matches (page 1 of 2)");
const page2 = paginate(rows301, 2);
assert.deepEqual([page2.page, page2.pages, page2.start, page2.end, page2.slice.length], [2, 2, 301, 301, 1]);
assert.equal(page2.slice[0][1], "f300.py");
assert.equal(formatCount(page2), "Showing 301–301 of 301 matches (page 2 of 2)");

const rows601 = Array.from({length: 601}, (_, i) => ["File added", `f${i}.py`]);
const first = paginate(rows601, 0);
assert.equal(first.page, 1);
assert.deepEqual(first.slice, rows601.slice(0, 300));
assert.equal(formatCount(first), "Showing 1–300 of 601 matches (page 1 of 3)");
for (const requested of [3, 4]) {
  const last = paginate(rows601, requested);
  assert.equal(last.page, 3);
  assert.deepEqual(last.slice, [["File added", "f600.py"]]);
  assert.equal(formatCount(last), "Showing 601–601 of 601 matches (page 3 of 3)");
}

// Filtering to a smaller set clamps back to page 1.
const filtered = paginate(rows301.filter(([, d]) => d === "f300.py"), 2);
assert.deepEqual([filtered.page, filtered.pages, filtered.start, filtered.end, filtered.slice.length], [1, 1, 1, 1, 1]);

// Export keeps every row even when a filter and pagination hide most of them.
{
  const rows=Array.from({length:350},(_,i)=>["File added","file"+i+".py"]);
  rows[349]=["File removed","gone.py"];
  const filtered=rows.filter(row=>row[1].includes("gone"));
  assert.equal(filtered.length,1);
  assert.equal(paginate(rows,2).slice.length,50);
  const exported=comparisonExport({name:"demo",version:"1.0",size:100},{name:"demo",version:"2.0",size:175},rows);
  assert.equal(exported.project,"demo");
  assert.equal(exported.before.version,"1.0");
  assert.equal(exported.after.version,"2.0");
  assert.equal(exported.size_delta,75);
  assert.equal(exported.changes.length,350);
  assert.deepEqual(exported.changes[349],{kind:"File removed",detail:"gone.py"});
  const actual=diff(a,b);
  assert.deepEqual(comparisonExport(a,b,actual).changes,actual.map(([kind,detail])=>({kind,detail})));
}
// Conservative dependency formatting normalization
assert.equal(normalizeDependency("requests (<3, >=2)"), normalizeDependency("requests>=2,<3"));
assert.equal(normalizeDependency("click[extra, dev] >= 8.0 ; python_version < '3.12'"), normalizeDependency("click[extra,dev]>=8.0; python_version<'3.12'"));
assert.notEqual(normalizeDependency('pkg; platform_release == "foo  bar"'), normalizeDependency('pkg; platform_release == "foo bar"'));
assert.notEqual(normalizeDependency("pkg @ https://example.com/pkg-(1).whl"), normalizeDependency("pkg @ https://example.com/pkg-1.whl"));
assert.notEqual(normalizeDependency("pkg @ https://example.org/pkg.whl;"), normalizeDependency("pkg @ https://example.org/pkg.whl"));
assert.equal(
  normalizeDependency("pkg @ https://example.org/pkg.whl;v=1 ; python_version < '3.12'"),
  normalizeDependency("pkg @ https://example.org/pkg.whl;v=1 ; python_version<'3.12'"),
);
assert.deepEqual(
  diff(
    {name:"orchard", version:"1.0", python:">=3.10", files:new Map(), size:0, deps:new Set(["pkg @ https://example.org/pkg.whl;"])},
    {name:"orchard", version:"1.1", python:">=3.10", files:new Map(), size:0, deps:new Set(["pkg @ https://example.org/pkg.whl"])},
  ),
  [
    ["Requirement removed", "pkg @ https://example.org/pkg.whl;"],
    ["Requirement added", "pkg @ https://example.org/pkg.whl"],
  ],
);

const base = {name:"orchard", version:"1.0", python:">=3.10", files:new Map(), size:0};
assert.deepEqual(
  diff(
    {...base, deps:new Set(["requests (<3, >=2)", 'pkg; extra == "dev"', "tool @ https://example.com/tool-(1).whl"])},
    {...base, deps:new Set(["requests>=2,<3", 'pkg ; extra=="dev"', "tool @ https://example.com/tool-(1).whl"])},
  ),
  [],
);
assert.deepEqual(
  diff(
    {...base, deps:new Set(["rich (>=12)", 'pkg; platform_release == "foo  bar"'])},
    {...base, deps:new Set(["rich (>=13)", 'pkg; platform_release == "foo bar"'])},
  ),
  [
    ["Requirement removed", "rich (>=12)"],
    ["Requirement removed", 'pkg; platform_release == "foo  bar"'],
    ["Requirement added", "rich (>=13)"],
    ["Requirement added", 'pkg; platform_release == "foo bar"'],
  ],
);
console.log("Browser wheel checks passed");
