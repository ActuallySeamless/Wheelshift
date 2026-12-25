// Run after python examples/demo.py with Node 22+.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {readWheel,diff} from "../docs/wheels.mjs";
const load=async v=>readWheel(await new Blob([await readFile("examples/orchard-"+v+"-py3-none-any.whl")]).arrayBuffer());
const a=await load("1.0"), b=await load("1.1");
assert.equal(b.size-a.size,3);
assert.equal(a.name,"orchard");
assert.deepEqual(diff(a,a),[]);
assert.equal(diff(a,b).length,4);
assert.throws(()=>diff(a,{...b,name:"different"}));
await assert.rejects(readWheel(new ArrayBuffer(20)));
console.log("Browser wheel checks passed");
