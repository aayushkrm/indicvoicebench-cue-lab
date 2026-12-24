/* Authored synthetic controls; no model or acoustic results. */
const assert=require("node:assert/strict"),data=require("../data/examples.json"),{compare}=require("../src/cue-check.js");
let n=0;assert.equal(data.status,"authored invented text examples only");
for(const x of data.examples)for(const [label,txt] of Object.entries(x.candidates)){const r=compare(x.kind,x.reference,txt,x.cue);assert.equal(r.state,label,x.id+" "+label);n++}
for(const t of [
 ["clock","A lantern starts at 19:26.","A lantern starts at 12:99 PM.","19:26","abstain"],
 ["clock","A lantern starts at 19:26.","A lantern stops at 19:26.","19:26","abstain"],
 ["clock","A lantern starts at 19:26.","A lantern starts at 19:26 or 19:27.","19:26","abstain"],
 ["clock","A lantern starts at 19:26.","A lantern starts at 19:26 PM.","19:26","abstain"],
 ["clock","A lantern starts at 19:26.","A lantern starts at 19:27.","19:26","reject"],
 ["clock","A lantern starts at 19:26.","A lantern starts at 19:26.","19:27","abstain"],
 ["identifier","The gate PIN is 0038.","The gate PIN is 38.","0038","reject"],
 ["identifier","The gate PIN is 0038.","The gate PIN is 00.38.","0038","abstain"],
 ["identifier","The gate PIN is 0038.","The gate PIN is 0038?","0038","abstain"],
 ["clock","A lantern starts at 19:26.","A lantern starts at 19:\u200e26.","19:26","abstain"]
])assert.equal(compare(...t.slice(0,4)).state,t[4]);
console.log(n+" constructed illustration labels verified; 10 separate parser guard controls.");
