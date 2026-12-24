/* Local source-only browser regression. No real service or measured data. */
const {chromium}=require("playwright"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict"),{pathToFileURL}=require("node:url"),{createHash}=require("node:crypto");
const root=path.resolve(__dirname,".."),data=require("../data/examples.json"),src=pathToFileURL(path.join(root,"index.html")).href;
const output=process.env.QA_OUTPUT_DIR||root;
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const widths=[[1440,960],[1051,820],[1024,800],[768,960],[681,844],[680,844],[390,844],[320,760],[280,760]];
(async()=>{
 const b=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||undefined,args:["--no-sandbox","--disable-dev-shm-usage"]});
 const requested=process.argv[2]?Number(process.argv[2]):null;
 const chosen=requested?widths.filter(x=>x[0]===requested):widths;
 assert.ok(chosen.length);
 const report={schema:"cue-lab-source-only-browser-proof/2",status:"authored invented text UI and technical regression controls only",html_sha256:sha(fs.readFileSync(path.join(root,"index.html"))),browser:b.version(),viewports:[],axe:{},external_request_count:0,page_error_count:0,no_js:null,reduced_motion:null,workflows:[]};
 try{
  for(const [w,h] of chosen){
   const c=await b.newContext({viewport:{width:w,height:h},reducedMotion:"no-preference"}),requests=[],errors=[];
   await c.route(/^https?:\/\//,r=>{requests.push(r.request().url());return r.abort()});
   const p=await c.newPage();p.setDefaultTimeout(8000);p.on("pageerror",e=>errors.push(String(e)));await p.goto(src);
   assert.equal(await p.locator("#decision").getAttribute("data-state"),"accept");
   await p.keyboard.press("Tab");assert.equal(await p.evaluate(()=>document.activeElement.className),"skip");
   assert.equal(await p.locator(".scenario").count(),6);assert.match(await p.locator("#fixture-closure").innerText(),/18\/18 authored/);
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth+1),false,"overflow "+w);
   assert.equal(await p.locator(".topnav a").filter({hasText:"Explore"}).isVisible(),true);
   assert.equal(await p.locator(".topnav a").filter({hasText:"Method"}).isVisible(),true);
   let n=0;
   for(const [i,s] of data.examples.entries()){
    await p.locator('[data-example="'+i+'"]').click();
    for(const k of ["accept","reject","abstain"]){
     await p.locator('[data-preset="'+k+'"]').click();
     assert.equal(await p.locator("#decision").getAttribute("data-state"),k);
     assert.equal(await p.locator("#candidate").inputValue(),s.candidates[k]);
     assert.equal(await p.locator('[data-preset="'+k+'"]').getAttribute("aria-pressed"),"true");
     n++;
    }
   }
   await p.locator('[data-example="0"]').click();
   const original=data.examples[0].candidates.accept,full=original+" ".repeat(480-original.length)+" but only if notified.";
   await p.locator("#candidate").fill("");await p.locator("#candidate").focus();await p.keyboard.insertText(full);
   assert.equal(await p.locator("#candidate").inputValue(),full,"browser must not truncate pasted candidate");
   assert.equal(await p.locator("#decision").getAttribute("data-state"),"abstain");
   assert.equal(await p.locator("#candidate").getAttribute("aria-invalid"),"true");
   assert.match(await p.locator("#candidate-count").innerText(),/too long; nothing truncated/);
   if(w===390){await p.locator("#candidate").blur();await p.waitForTimeout(950);await p.screenshot({path:path.join(output,"preview-390-overlong.png"),fullPage:true});}
   await p.locator("#reset").click();assert.equal(await p.locator("#decision").getAttribute("data-state"),"accept");
   assert.equal(await p.locator("#candidate").getAttribute("aria-invalid"),"false");
   await p.locator("#candidate").fill("The gallery shutters lock at 9:46\u2028PM.");
   assert.equal(await p.locator("#decision").getAttribute("data-state"),"abstain");
   await p.locator("#candidate").fill('<img src=x onerror="window.__cueLabProbe=1">');
   assert.equal(await p.locator("#decision").getAttribute("data-state"),"abstain");
   assert.deepEqual(await p.evaluate(()=>({executed:Boolean(window.__cueLabProbe),images:document.querySelectorAll("img").length})),{executed:false,images:0});
   // Keyboard move from one variant to another, then activate; no hidden focus.
   await p.locator('[data-preset="reject"]').focus();await p.keyboard.press("Tab");
   assert.equal(await p.evaluate(()=>document.activeElement.dataset.preset),"abstain");
   await p.keyboard.press("Enter");assert.equal(await p.locator("#decision").getAttribute("data-state"),"abstain");
   const shortcutVisible=await p.locator("#decision-shortcut").isVisible();
   assert.equal(shortcutVisible,w<=680);
   if(shortcutVisible){
    assert.match(await p.locator("#decision-shortcut").innerText(),/Decision: Abstain/);
    await p.locator("#decision-shortcut").click();await p.waitForTimeout(600);
    assert.equal(await p.evaluate(()=>document.activeElement.id),"decision");
    assert.ok(await p.evaluate(()=>document.querySelector("#decision").getBoundingClientRect().y>=-1&&document.querySelector("#decision").getBoundingClientRect().y<innerHeight));
   }
   await p.locator("#replay").focus();await p.keyboard.press("Enter");
   const animation=await p.evaluate(()=>getComputedStyle(document.querySelector(".trace-row"),"::before").animationName);
   assert.equal(animation,"traceSweep");
   await p.waitForTimeout(100);
   const t1=await p.evaluate(()=>getComputedStyle(document.querySelector(".trace-row"),"::before").transform);
   await p.waitForTimeout(170);
   const t2=await p.evaluate(()=>getComputedStyle(document.querySelector(".trace-row"),"::before").transform);
   assert.notEqual(t1,t2,"trace actually moves");assert.notEqual(t1,"none");
   const focus=await p.evaluate(()=>getComputedStyle(document.querySelector("#replay")).outlineColor);
   assert.equal(focus,"rgb(213, 244, 136)");
   // Enforced CSP must prevent unapproved inline code. Automation executes
   // this test through the browser debugger, not through the page's CSP.
   const csp=await p.evaluate(async()=>{
    const violations=[];document.addEventListener("securitypolicyviolation",e=>violations.push(e.violatedDirective),{once:true});
    const s=document.createElement("script");s.textContent="window.__unapprovedInline=1";document.body.append(s);
    await new Promise(r=>setTimeout(r,100));s.remove();
    return {executed:Boolean(window.__unapprovedInline),violations};
   });
   assert.equal(csp.executed,false);assert.ok(csp.violations.some(x=>x.startsWith("script-src")));
   assert.equal(await p.evaluate(()=>getComputedStyle(document.body).backgroundColor),"rgb(243, 240, 232)");
   await p.locator("#reset").click();await p.locator("#reset").blur();await p.evaluate(()=>window.scrollTo({top:0,behavior:"instant"}));await p.waitForTimeout(950);
   if(w===1440||w===390||w===320){
    await p.screenshot({path:path.join(output,"preview-"+w+".png"),fullPage:w!==1440});
   }
   if(w===1440||w===390||w===320){
    // axe is injected by the local debugger for accessibility testing. The
    // page itself retains enforced hash CSP (as proven above).
    await p.evaluate(fs.readFileSync(require.resolve("axe-core/axe.min.js"),"utf8"));
    const scan=async()=>p.evaluate(async()=>{
     const x=await axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]},resultTypes:["violations"]});
     return x.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}));
    });
    for(const state of ["accept","reject","abstain"]){await p.locator('[data-preset="'+state+'"]').click();report.axe[state+"-"+w]=await scan()}
   }
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth+1),false,"post-action overflow "+w);
   assert.deepEqual(requests,[]);assert.deepEqual(errors,[]);
   report.viewports.push({width:w,height:h,fixture_ui_checks:n,overflow:false,nav_visible:true,full_overlong_text_retained:true,invalid_line_abstained:true,inert_markup:true,keyboard_variant_activation:true,mobile_decision_jump:shortcutVisible,trace_motion_observed:true,dark_focus_color:focus,unapproved_inline_script_blocked:true,external_request_count:requests.length,page_error_count:errors.length});
   await c.close();
  }
  if(!requested||requested===1440){
   const c=await b.newContext({viewport:{width:1440,height:960},javaScriptEnabled:false});const p=await c.newPage();await p.goto(src);
   assert.equal(await p.locator("#state-word").innerText(),"Not evaluated");assert.ok(await p.locator(".noscript-note").isVisible());assert.ok(await p.locator("#replay").isDisabled());report.no_js="unevaluated status and explicit notice";await c.close();
  }
  if(!requested||requested===390){
   const c=await b.newContext({viewport:{width:390,height:844},reducedMotion:"reduce"});const p=await c.newPage();await p.goto(src);
   await p.locator("#replay").click();
   assert.equal(await p.evaluate(()=>getComputedStyle(document.querySelector(".trace-row"),"::before").animationName),"none");
   report.reduced_motion=true;await c.close();
  }
  report.workflows=["All 18 fixed authored controls at every viewport, untruncated overlong input with abstention, Unicode line guard, inert markup, keyboard activation, mobile decision jump, actual trace motion, hashed CSP blocks unapproved inline script, visible keyboard focus; no external requests or service calls."];
  const filename=requested?"browser-qa-"+requested+".json":"browser-qa.json";
  fs.writeFileSync(path.join(output,filename),JSON.stringify(report,null,2)+"\n");
  const violations=Object.values(report.axe).flat();
  assert.deepEqual(violations,[],"accessibility audit failed: "+JSON.stringify(violations));
  console.log("PASS "+chosen.length+" viewport(s), "+Object.keys(report.axe).length+" axe scans, "+report.viewports.reduce((n,v)=>n+v.fixture_ui_checks,0)+" actual authored UI checks, no external requests/errors.");
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
