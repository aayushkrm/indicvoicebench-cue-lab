/* Constructed written change-review controls. No browser, model or human data. */
'use strict';
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const vm = require('node:vm');
const corePath=path.join(__dirname,'../src/cue-check.js');
const adapterPath=path.join(__dirname,'../src/cue-change-review.js');
const coreBytes=fs.readFileSync(corePath), adapterBytes=fs.readFileSync(adapterPath);
const source=adapterBytes.toString('utf8');
const fixture=require('./change-review-controls.json');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
assert.equal(sha(coreBytes),fixture.core_sha256);
assert.equal(sha(fs.readFileSync(path.join(__dirname,'../data/examples.json'))),fixture.catalog_sha256);
const core=require(corePath), api=require(adapterPath);
const stringify=JSON.stringify;
const SCHEMA='cue-lab-time-code-change-input/1';
const expectedById=new Map(fixture.expected.map(x=>[x.id,x]));
const controls=[...fixture.visible_catalog_pairs,...fixture.novel_boundary_pairs];
const standard=controls[0].input;
const standardExpected=expectedById.get(controls[0].id).expected_report;
const keys=['schema','kind','proposal_status','baseline_comparison','proposed_comparison','transition','flags'];
assert.deepEqual(Object.keys(api),['compareChange','ChangeReviewError','MAX_TRANSPORT_UNITS']);
assert(Object.isFrozen(api));assert.equal(api.MAX_TRANSPORT_UNITS,2048);
assert.equal(fixture.visible_catalog_pairs.length,54);
assert.equal(fixture.novel_boundary_pairs.length,24);
assert.equal(fixture.expected.length,78);
assert.equal(expectedById.size,78);
assert.equal(fixture.json_refusals.length,61);
assert.equal(fixture.non_json_boundary_recipes.length,18);

function fresh() {return vm.createContext(Object.create(null));}
function run(ctx,code) {return vm.runInContext(code,ctx,{timeout:2000});}
function loadGlobal(ctx) {return vm.runInContext(source,ctx,{filename:'cue-change-review.js',timeout:2000});}
function realGlobal() {
 const ctx=fresh();
 vm.runInContext(coreBytes.toString('utf8'),ctx,{filename:'cue-check.js',timeout:2000});
 loadGlobal(ctx);
 assert.equal(run(ctx,'Object.isFrozen(CueLabChangeReview)'),true);
 assert.equal(run(ctx,'CueLabChangeReview.MAX_TRANSPORT_UNITS'),2048);
 return ctx;
}
function ownInput(ctx,input=standard) {
 ctx.inputJSON=stringify(input);
 return run(ctx,'JSON.parse(inputJSON)');
}
function apply(ctx,input=standard) {
 ctx.inputJSON=stringify(input);
 return run(ctx,'CueLabChangeReview.compareChange(JSON.parse(inputJSON))');
}
function errorIs(fn,code,errorClass=null) {
 assert.throws(fn,e=>{
   if(errorClass!==null)assert(e instanceof errorClass);
   assert.equal(e.name,'ChangeReviewError');
   assert.equal(e.message,code);
   assert.equal(e.code,code);
   assert.equal(Object.prototype.hasOwnProperty.call(e,'cause'),false);
   return true;
 });
}
function vmError(ctx,code,expression,errorClass=true) {
 errorIs(()=>run(ctx,expression),code,errorClass?run(ctx,'CueLabChangeReview.ChangeReviewError'):null);
}
// Mock trusted same-realm function in a clean VM, with exact call recording.
function fake(setup='') {
 const ctx=fresh();
 run(ctx,`
 globalThis.calls=[];
 globalThis.goodTrace=(state="accept")=>({state,reason:"invented-reason",observed:null,detail:"invented-detail"});
 globalThis.response=(...args)=>goodTrace();
 globalThis.CueLab={MAX_TEXT_LENGTH:480,compare:function(...args){calls.push(args);return response(...args);}};
 ${setup}
 `);
 loadGlobal(ctx);
 ctx.inputJSON=stringify(standard);
 return ctx;
}
function calls(ctx,n) {assert.equal(run(ctx,'calls.length'),n);}
function checkOutput(got,expected){
 const out=stringify(got);
 assert.equal(out,stringify(expected.expected_report));
 assert.equal(sha(Buffer.from(out,'utf8')),expected.expected_report_sha256);
 assert.deepEqual(Object.keys(got),keys);
 assert.deepEqual(Object.keys(got.transition),['baseline','proposed']);
 assert.deepEqual(Object.keys(got.flags),['lost_accept','newly_rejected','newly_unresolved']);
}
const done=new Set();
function recipe(name,fn){
 assert(!done.has(name));
 fn();done.add(name);
}

recipe('full-direct-trace-parity',()=>{
 const global=realGlobal();
 const coverage={clock:{},identifier:{}};
 for (const kind of Object.keys(coverage))for(const a of ['accept','reject','abstain']){
   coverage[kind][a]={accept:0,reject:0,abstain:0};
 }
 for (const item of controls){
   const expected=expectedById.get(item.id), x=item.input, before=stringify(x);
   assert(expected);
   const out=api.compareChange(x);
   checkOutput(out,expected);
   checkOutput(apply(global,x),expected);
   assert.equal(stringify(x),before);
   assert.equal(stringify(out.baseline_comparison),stringify(core.compare(x.kind,x.reference,x.baseline,x.stipulatedCue)));
   assert.equal(stringify(out.proposed_comparison),stringify(core.compare(x.kind,x.reference,x.proposed,x.stipulatedCue)));
   assert.equal(out.baseline_comparison.state,item.expectedBaselineState);
   assert.equal(out.proposed_comparison.state,item.expectedProposedState);
   if(item.expectedReasons)assert.deepEqual([out.baseline_comparison.reason,out.proposed_comparison.reason],item.expectedReasons);
   if(expected.family==='visible-catalog')coverage[x.kind][item.expectedBaselineState][item.expectedProposedState]++;
 }
 assert.deepEqual(coverage,fixture.visible_catalog_transition_coverage);
});

recipe('valid-input-only-core-calls',()=>{
 const global=realGlobal(),spy=fake();
 for (const item of fixture.json_refusals){
   errorIs(()=>api.compareChange(item.input),item.expectedCode,api.ChangeReviewError);
   global.inputJSON=stringify(item.input);
   vmError(global,item.expectedCode,'CueLabChangeReview.compareChange(JSON.parse(inputJSON))');
   spy.inputJSON=stringify(item.input);
   vmError(spy,item.expectedCode,'CueLabChangeReview.compareChange(JSON.parse(inputJSON))');
 }
 calls(spy,0);
 // Every valid pair goes through one captured call for each exact side,
 // without repairing, truncating, coalescing or separately matching the cue.
 for(const item of controls){
   const x=item.input;
   spy.inputJSON=stringify(x);
   const n=run(spy,'calls.length');
   apply(spy,x);
   assert.equal(run(spy,'calls.length'),n+2);
   assert.equal(run(spy,`JSON.stringify(calls.slice(${n}))`),stringify([
     [x.kind,x.reference,x.baseline,x.stipulatedCue],
     [x.kind,x.reference,x.proposed,x.stipulatedCue],
   ]));
 }
 calls(spy,156);
});

recipe('frozen-sealed-and-null-proto',()=>{
 const global=realGlobal(), before=stringify(standard);
 for (const x of [Object.freeze({...standard}),Object.seal({...standard}),Object.assign(Object.create(null),standard)]){
   assert.equal(stringify(api.compareChange(x)),stringify(standardExpected));
   assert.equal(stringify(x),before);
 }
 global.inputJSON=before;
 for (const expr of ['Object.freeze(JSON.parse(inputJSON))','Object.seal(JSON.parse(inputJSON))',
                    'Object.assign(Object.create(null),JSON.parse(inputJSON))']){
   assert.equal(run(global,`JSON.stringify(CueLabChangeReview.compareChange(${expr}))`),stringify(standardExpected));
 }
});

recipe('custom-prototype-and-cross-realm',()=>{
 const x=Object.assign(Object.create({name:'invented'}),standard);
 class Inherited {constructor(){Object.assign(this,standard)}}
 const inherited=Object.create({schema:SCHEMA});for(const k of Object.keys(standard))if(k!=='schema')inherited[k]=standard[k];
 for (const bad of [x,new Inherited(),inherited,new Date(0),new String('invented')]){
   errorIs(()=>api.compareChange(bad),'invalid_change',api.ChangeReviewError);
 }
 const ctx=fake(),realmRecord=ownInput(ctx);
 errorIs(()=>api.compareChange(realmRecord),'invalid_change',api.ChangeReviewError);
 ctx.hostRecord=standard;
 vmError(ctx,'invalid_change','CueLabChangeReview.compareChange(hostRecord)');
 for (const expr of [
   'Object.assign(Object.create({}),JSON.parse(inputJSON))',
   'new (class X{constructor(){Object.assign(this,JSON.parse(inputJSON))}})()',
   '(()=>{const o=JSON.parse(inputJSON); delete o.schema;return Object.assign(Object.create({schema:"cue-lab-time-code-change-input/1"}),o)})()',
 ]) vmError(ctx,'invalid_change',`CueLabChangeReview.compareChange(${expr})`);
 calls(ctx,0);
});

recipe('non-enumerable-missing-and-extra-symbol',()=>{
 const ctx=fake();
 const exprs=[
  'Object.defineProperty(JSON.parse(inputJSON),"schema",{enumerable:false})',
  'Object.defineProperty(JSON.parse(inputJSON),"invented-extra",{value:"fictional",enumerable:false})',
  'Object.defineProperty(JSON.parse(inputJSON),Symbol("invented"),{value:1,enumerable:true})',
  'Object.defineProperty(JSON.parse(inputJSON),Symbol("invented"),{value:1,enumerable:false})'
 ];
 for(const expr of exprs){
   vmError(ctx,'invalid_change',`CueLabChangeReview.compareChange(${expr})`);
   const obj=(()=>{const o={...standard};if(expr.includes('schema'))return Object.defineProperty(o,'schema',{enumerable:false});
     if(expr.includes('invented-extra'))return Object.defineProperty(o,'invented-extra',{value:'fictional',enumerable:false});
     return Object.defineProperty(o,Symbol('invented'),{value:1,enumerable:expr.endsWith('true})')});})();
   errorIs(()=>api.compareChange(obj),'invalid_change',api.ChangeReviewError);
 }
 calls(ctx,0);
});

recipe('accessor-never-read',()=>{
 let reads=0;
 for (const k of ['schema','kind','reference','baseline','proposed','stipulatedCue']){
   for(const descriptor of [{get(){reads++;throw Error('fictional raw getter')}},{set(_){reads++}}]){
     const bad={...standard};Object.defineProperty(bad,k,{...descriptor,enumerable:true});
     errorIs(()=>api.compareChange(bad),'invalid_change',api.ChangeReviewError);
   }
 }
 assert.equal(reads,0);
 const ctx=fake();run(ctx,'globalThis.gets=0');
 for (const k of Object.keys(standard)){
   vmError(ctx,'invalid_change',`CueLabChangeReview.compareChange(Object.defineProperty(JSON.parse(inputJSON),${stringify(k)},{enumerable:true,get(){gets++;throw Error("invented")}}))`);
   vmError(ctx,'invalid_change',`CueLabChangeReview.compareChange(Object.defineProperty(JSON.parse(inputJSON),${stringify(k)},{enumerable:true,set(v){gets++}}))`);
 }
 assert.equal(run(ctx,'gets'),0);
 calls(ctx,0);
});

recipe('non-JSON-primitives',()=>{
 const ctx=fake();
 const localValues=[undefined,NaN,Infinity,1n,Symbol('invented'),()=>0,new String('invented')];
 const expressions=['undefined','NaN','Infinity','1n','Symbol("invented")','(()=>0)','new String("invented")'];
 for(const k of Object.keys(standard)){
   const code=k==='schema'?'invalid_schema':k==='kind'?'invalid_kind':'invalid_text';
   for(const v of localValues)errorIs(()=>api.compareChange({...standard,[k]:v}),code,api.ChangeReviewError);
   for(const expr of expressions)vmError(ctx,code,`CueLabChangeReview.compareChange({...JSON.parse(inputJSON),[${stringify(k)}]:${expr}})`);
 }
 calls(ctx,0);
});

recipe('introspection-throws',()=>{
 const ctx=fake();
 run(ctx,'globalThis.traps=0');
 vmError(ctx,'invalid_change','CueLabChangeReview.compareChange(new Proxy(JSON.parse(inputJSON),{ownKeys(){traps++;throw Error("fictional raw detail")}}))');
 vmError(ctx,'invalid_change','CueLabChangeReview.compareChange(new Proxy(JSON.parse(inputJSON),{getPrototypeOf(){traps++;throw Error("fictional raw detail")}}))');
 assert.equal(run(ctx,'traps'),2);calls(ctx,0);
 let traps=0;
 const bad=new Proxy({...standard},{ownKeys(){traps++;throw Error('fictional raw detail')}});
 errorIs(()=>api.compareChange(bad),'invalid_change',api.ChangeReviewError);assert.equal(traps,1);
});

recipe('global-dependency-missing-interface',()=>{
 for(const setup of ['','globalThis.CueLab=null','globalThis.CueLab="invalid"',
    'globalThis.CueLab={MAX_TEXT_LENGTH:480,compare:3}',
    'globalThis.CueLab={MAX_TEXT_LENGTH:481,compare(){}}',
    'globalThis.CueLab={MAX_TEXT_LENGTH:"480",compare(){}}',
    'globalThis.CueLab={MAX_TEXT_LENGTH:480,get compare(){throw Error("fictional dependency")}}',
    'globalThis.CueLab={get MAX_TEXT_LENGTH(){throw Error("fictional dependency")},compare(){}}',
    'Object.defineProperty(globalThis,"CueLab",{get(){throw Error("fictional dependency")}})']){
   const ctx=fresh();if(setup)run(ctx,setup);
   errorIs(()=>loadGlobal(ctx),'dependency_unavailable');
   assert.equal(run(ctx,'Object.prototype.hasOwnProperty.call(globalThis,"CueLabChangeReview")'),false);
 }
});

recipe('fixed-commonjs-missing-dependency',()=>{
 const ctx=fresh();run(ctx,'globalThis.module={exports:{}};globalThis.requests=[];globalThis.require=(p)=>{requests.push(p);throw Error("fictional module path")};');
 errorIs(()=>loadGlobal(ctx),'dependency_unavailable');
 assert.equal(run(ctx,'JSON.stringify(requests)'),stringify(['./cue-check.js']));
 assert.equal(run(ctx,'Object.keys(module.exports).length'),0);
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'cue-change-review-test-'));
 try {
   const only=path.join(temp,'cue-change-review.js');
   fs.writeFileSync(only,adapterBytes,{flag:'wx',mode:0o600});
   errorIs(()=>require(only),'dependency_unavailable');
 }finally {fs.rmSync(temp,{recursive:true,force:true});}
});

recipe('fixed-relative-module-only',()=>{
 const ctx=fresh();run(ctx,`
 globalThis.module={exports:{}};
 globalThis.requests=[];
 globalThis.CueLab={MAX_TEXT_LENGTH:480,compare(){throw Error("wrong global fallback")}};
 globalThis.require=(p)=>{requests.push(p);return {MAX_TEXT_LENGTH:480,compare(){return {state:"accept",reason:"r",observed:null,detail:"d"}}}};
 `);
 loadGlobal(ctx);ctx.inputJSON=stringify(standard);
 assert.equal(run(ctx,'JSON.stringify(requests)'),stringify(['./cue-check.js']));
 assert.equal(run(ctx,'Object.isFrozen(module.exports)'),true);
 assert.equal(run(ctx,'module.exports.compareChange(JSON.parse(inputJSON)).proposal_status'),'ALL_WRITTEN_CHECKS_ACCEPTED');
 assert.equal(run(ctx,'Object.prototype.hasOwnProperty.call(globalThis,"CueLabChangeReview")'),false);
 const browser=fresh();
 vm.runInContext(coreBytes.toString('utf8'),browser,{filename:'cue-check.js',timeout:2000});
 run(browser,`
 globalThis.original=globalThis.CueLab;
 globalThis.traps=0;
 for(const name of ["require","process","fetch","XMLHttpRequest","document","window","localStorage","sessionStorage","navigator","WebSocket"]){
   Object.defineProperty(globalThis,name,{get(){traps++;throw Error("forbidden ambient access")}});
 }
 `);
 loadGlobal(browser);
 checkOutput(apply(browser,standard),expectedById.get(controls[0].id));
 assert.equal(run(browser,'traps'),0);
 assert.equal(run(browser,'CueLab===original'),true);
});

recipe('captured-compare-and-fresh-output',()=>{
 const ctx=fake(`
 globalThis.compareReads=0;
 globalThis.traceA={state:"reject",reason:"invented-a",observed:"0007",detail:"a"};
 globalThis.traceB={state:"accept",reason:"invented-b",observed:"0008",detail:"b"};
 globalThis.coreCompare=CueLab.compare;
 Object.defineProperty(CueLab,"compare",{configurable:true,get(){compareReads++;return coreCompare}});
 globalThis.response=(...args)=>{if(calls.length===1){inFlight.proposed="invented mutation";inFlight.stipulatedCue="invented cue mutation";return traceA;}return traceB;};
 `);
 assert.equal(run(ctx,'compareReads'),1);
 const actualArgs=[[standard.kind,standard.reference,standard.baseline,standard.stipulatedCue],
                   [standard.kind,standard.reference,standard.proposed,standard.stipulatedCue]];
 run(ctx,`
 Object.defineProperty(CueLab,"compare",{value:()=>{throw Error("wrong later dependency")}});
 globalThis.inFlight=JSON.parse(inputJSON);
 globalThis.full= CueLabChangeReview.compareChange(inFlight);
 `);
 assert.equal(run(ctx,'compareReads'),1);calls(ctx,2);
 assert.equal(run(ctx,'JSON.stringify(calls)'),stringify(actualArgs));
 assert.equal(run(ctx,'full.baseline_comparison===traceA && full.proposed_comparison===traceB'),true);
 // The mock returned traces unchanged, not a recomputed or normalized trace.
 assert.equal(run(ctx,'full.proposal_status'),'ALL_WRITTEN_CHECKS_ACCEPTED');
 assert.equal(run(ctx,'full.transition.baseline'),'reject');
 const a=api.compareChange(standard),b=api.compareChange(standard);
 assert.notEqual(a,b);assert.notEqual(a.baseline_comparison,b.baseline_comparison);
 assert.notEqual(a.proposed_comparison,b.proposed_comparison);
 assert.notEqual(a.transition,b.transition);assert.notEqual(a.flags,b.flags);
 assert.equal(stringify(a),stringify(b));
 const global=realGlobal();global.inputJSON=stringify(standard);
 assert.equal(run(global,`(()=>{const x=JSON.parse(inputJSON),a=CueLabChangeReview.compareChange(x),b=CueLabChangeReview.compareChange(x);
 return a!==b&&a.baseline_comparison!==b.baseline_comparison&&a.proposed_comparison!==b.proposed_comparison&&a.transition!==b.transition&&a.flags!==b.flags&&JSON.stringify(a)===JSON.stringify(b)&&JSON.stringify(x)===inputJSON;})()`),true);
});

recipe('baseline-throw',()=>{
 const ctx=fake('response=()=>{throw {toString(){throw Error("must not stringify")},raw:"fictional"}};');
 vmError(ctx,'comparison_failed','CueLabChangeReview.compareChange(JSON.parse(inputJSON))');
 calls(ctx,1);
});

recipe('proposed-throw',()=>{
 const ctx=fake('response=()=>{if(calls.length===2)throw {toString(){throw Error("must not stringify")},raw:"fictional"};return goodTrace();};');
 vmError(ctx,'comparison_failed','CueLabChangeReview.compareChange(JSON.parse(inputJSON))');
 calls(ctx,2);
});

const badTraces=[
 'null','[]','undefined','1','"wrong"','Object.assign(Object.create({}),goodTrace())',
 '{...goodTrace(),extra:"invented"}','(()=>{const t=goodTrace();delete t.reason;return t})()',
 '{...goodTrace(),state:"ACCEPT"}','{...goodTrace(),state:new String("accept")}',
 '{...goodTrace(),reason:false}','{...goodTrace(),detail:null}','{...goodTrace(),observed:1}',
 'Object.defineProperty(goodTrace(),"state",{enumerable:false})',
 'Object.defineProperty(goodTrace(),"observed",{enumerable:true,get(){getterReads++;throw Error("raw getter")}})',
 'Object.defineProperty(goodTrace(),Symbol("x"),{value:1})',
 'Object.defineProperty(goodTrace(),"extra",{value:1,enumerable:false})',
 'new Proxy(goodTrace(),{ownKeys(){throw Error("raw trap")}})',
];
function badTraceSide(side){
 for(const variant of badTraces){
   const ctx=fake(`globalThis.getterReads=0;response=()=>calls.length===${side}?(${variant}):goodTrace();`);
   vmError(ctx,'unexpected_comparison_result','CueLabChangeReview.compareChange(JSON.parse(inputJSON))');
   calls(ctx,side);assert.equal(run(ctx,'getterReads'),0);
 }
}
recipe('malformed-baseline-trace',()=>badTraceSide(1));
recipe('malformed-proposed-trace',()=>badTraceSide(2));

recipe('literal-no-truncation',()=>{
 const ctx=fake();
 const max='🙂'.repeat(1024);
 assert.equal(max.length,2048);
 const x={schema:SCHEMA,kind:'clock',reference:max,baseline:max,proposed:max,stipulatedCue:max};
 apply(ctx,x);calls(ctx,2);
 assert.equal(run(ctx,'JSON.stringify(calls)'),stringify([[x.kind,max,max,max],[x.kind,max,max,max]]));
 const before=run(ctx,'calls.length');
 ctx.inputJSON=stringify({...x,proposed:max+'x'});
 vmError(ctx,'text_transport_limit','CueLabChangeReview.compareChange(JSON.parse(inputJSON))');
 calls(ctx,before);
 const native=controls.find(x=>x.id==='supplementary-utf16-limit').input;
 assert.equal(native.baseline.length,480);assert.equal(native.proposed.length,481);
 const out=api.compareChange(native);
 assert.equal(out.baseline_comparison.state,'accept');
 assert.equal(out.proposed_comparison.reason,'text-too-long');
 const reference=controls.find(x=>x.id==='reference-over-native-limit').input;
 assert.equal(api.compareChange(reference).proposed_comparison.reason,'invalid-text');
});

recipe('closed-output-order-and-privacy',()=>{
 const x={...standard,reference:'FICTIONAL_FULL_SURFACE_NOT_ECHOED',baseline:'FICTIONAL_BASELINE_NOT_ECHOED',proposed:'FICTIONAL_PROPOSAL_NOT_ECHOED'};
 const r=api.compareChange(x);
 assert.deepEqual(Object.keys(r),keys);
 for (const trace of [r.baseline_comparison,r.proposed_comparison])assert.deepEqual(Object.keys(trace),['state','reason','observed','detail']);
 assert.deepEqual(Object.keys(r.transition),['baseline','proposed']);
 assert.deepEqual(Object.keys(r.flags),['lost_accept','newly_rejected','newly_unresolved']);
 assert(!stringify(r).includes('FICTIONAL_'));
 // The observed typed code can legitimately be returned by the original Core:
 const y=controls.find(item=>item.id==='identifier-leading-zero-recovered').input;
 assert.equal(api.compareChange(y).proposed_comparison.observed,'0007');
 errorIs(()=>api.compareChange({...x,kind:'FICTIONAL_UNSUPPORTED_KIND'}),'invalid_kind',api.ChangeReviewError);
});

assert.deepEqual([...done].sort(),fixture.non_json_boundary_recipes.map(x=>x.id).sort());
console.log('78 complete constructed pairs and 61 malformed inputs verified in each of CommonJS and isolated VM.');
console.log('18 separate dependency, descriptor and fault boundary recipes verified.');
