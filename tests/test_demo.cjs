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
// An identical negated relation must not become a supported affirmative time.
assert.deepEqual(compare("clock","The lantern does not light at 19:26.","The lantern does not light at 7:26 PM.","19:26"),
 {state:"abstain",reason:"uncertain-relation",observed:null,detail:"An uncertain, qualified, negated, or competing relation needs review."});
console.log(n+" constructed illustration labels verified; 11 separate parser guard controls.");
// Independent technical regressions for full input / one-line boundary.
const sample=data.examples[0], valid=sample.candidates.accept;
const long=valid+" ".repeat(480-valid.length)+" but confirmation is still pending.";
assert.equal(compare(sample.kind,sample.reference,long,sample.cue).reason,"text-too-long");
assert.equal(compare(sample.kind,sample.reference,valid+" ".repeat(480-valid.length),sample.cue).state,"accept");
for(const c of ["\u2028","\u2029","\ufeff","\u061c","\u00ad","\u0085","\u0000","\ud800"]){
 const damaged=valid.replace(" PM",c+"PM");
 assert.equal(compare(sample.kind,sample.reference,damaged,sample.cue).state,"abstain","invisible/line separator "+c.codePointAt(0).toString(16));
}
assert.equal(compare(sample.kind,sample.reference,valid.replace(" PM","\u00a0PM"),sample.cue).state,"accept","ordinary nonbreaking space");
assert.equal(compare(sample.kind,sample.reference,"<img src=x onerror=alert(1)>",sample.cue).state,"abstain");
console.log("12 additional input-boundary regressions verified.");
