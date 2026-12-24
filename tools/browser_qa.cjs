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
 const report={schema:"cue-lab-source-only-browser-proof/3",status:"authored invented text UI and technical regression controls only",html_sha256:sha(fs.readFileSync(path.join(root,"index.html"))),browser:b.version(),viewports:[],axe:{},external_request_count:0,page_error_count:0,no_js:null,reduced_motion:null,workflows:[]};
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
   assert.equal(await p.locator(".topnav a[href='#workflow']").isVisible(),true);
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
   const auditWidth=w===1440||w===390||w===320;
   const scan=async()=>p.evaluate(async()=>{
    const x=await axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]},resultTypes:["violations"]});
    return x.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}));
   });
   if(auditWidth){
    // axe is injected by the local debugger for accessibility testing. The
    // page itself retains enforced hash CSP (as proven above).
    await p.evaluate(fs.readFileSync(require.resolve("axe-core/axe.min.js"),"utf8"));
    for(const state of ["accept","reject","abstain"]){await p.locator('[data-preset="'+state+'"]').click();report.axe[state+"-"+w]=await scan()}
   }
   // Actual optional workflow navigation, keyboard, motion and isolated scope.
   await p.locator('[data-preset="reject"]').click();
   const before={state:await p.locator("#decision").getAttribute("data-state"),candidate:await p.locator("#candidate").inputValue()};
   await p.locator(".topnav a[href='#workflow']").click();await p.waitForTimeout(650);
   assert.equal(await p.evaluate(()=>document.activeElement.id),"workflow");
   assert.match(await p.locator(".workflow-scope").innerText(),/Mock-tested clients only/);
   assert.match(await p.locator(".local-note").innerText(),/no credential fields.*no API calls/);
   assert.equal(await p.locator("audio,video,iframe,form,input[type=password],input[type=file]").count(),0);
   const links=await p.locator("#workflow a[target='_blank']").evaluateAll(nodes=>nodes.map(n=>({href:n.getAttribute("href"),rel:n.getAttribute("rel")})));
   const expectedLinks=["https://github.com/aayushkrm/indicvoicebench-cue-lab/blob/main/public-fixture-tools/README.md",
     "https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/rest-api",
     "https://github.com/aayushkrm/indicvoicebench-cue-lab/blob/main/public-transcription/README.md",
     "https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api",
     "https://github.com/aayushkrm/indicvoicebench-cue-lab/blob/main/public-fixture-tools/README.md",
     "https://docs.sarvam.ai/api/token-factory/decisions-api"];
   assert.deepEqual(links.map(l=>l.href),expectedLinks);
   assert.ok(links.every(l=>l.rel.split(/\s+/).includes("noopener")&&l.rel.split(/\s+/).includes("noreferrer")));
   const checkStage=async(i)=>{
    assert.equal(await p.locator("#workflow-runner").getAttribute("data-stage"),String(i));
    assert.equal(await p.locator('[data-workflow-stage="'+i+'"]').getAttribute("aria-pressed"),"true");
    assert.equal(await p.locator('.workflow-step[aria-pressed="true"]').count(),1);
    assert.equal(await p.locator(".workflow-panel:visible").count(),1);
    const panel=["#workflow-synthesis","#workflow-transcription","#workflow-comparison"][i];
    assert.ok(await p.locator(panel).isVisible());
   };
   await checkStage(0);
   const progress=()=>p.evaluate(()=>document.querySelector(".workflow-progress").getBoundingClientRect().width/document.querySelector(".workflow-track").getBoundingClientRect().width);
   const start=await progress();assert.ok(Math.abs(start-1/3)<0.01);
   if(auditWidth){
    report.axe["workflow-1-"+w]=await scan();
    if(w===1440||w===390)await p.locator("#workflow").screenshot({path:path.join(output,"workflow-"+w+"-stage1.png")});
   }
   await p.locator("#stage-synthesis").focus();await p.keyboard.press("Tab");
   assert.equal(await p.evaluate(()=>document.activeElement.id),"stage-transcription");
   await p.keyboard.press("Enter");await checkStage(1);
   const motionSamples=await p.evaluate(async()=>{
    const samples=[];
    const fraction=()=>document.querySelector(".workflow-progress").getBoundingClientRect().width/document.querySelector(".workflow-track").getBoundingClientRect().width;
    for(const delay of [0,80,120,160,240]){
     if(delay)await new Promise(r=>setTimeout(r,delay));
     samples.push(Number(fraction().toFixed(4)));
    }
    return samples;
   });
   assert.ok(motionSamples.some(v=>v>0.35&&v<0.65),"actual progressive rail movement observable");
   assert.ok(Math.abs(motionSamples.at(-1)-2/3)<0.012);
   assert.equal(await p.locator("#workflow-status").innerText(),"Stage 2 of 3: Transcribe");
   assert.equal(await p.evaluate(()=>getComputedStyle(document.querySelector("#workflow-transcription")).animationName),"workflowReveal");
   if(auditWidth){
    report.axe["workflow-2-"+w]=await scan();
    if(w===1440||w===390||w===320){
     await p.locator("#stage-transcription").blur();
     await p.locator("#workflow").screenshot({path:path.join(output,"workflow-"+w+"-stage2.png")});
     await p.locator("#stage-transcription").focus();
    }
   }
   await p.keyboard.press("ArrowRight");await checkStage(2);
   assert.equal(await p.evaluate(()=>document.activeElement.id),"stage-comparison");
   await p.waitForTimeout(600);
   assert.ok(Math.abs(await progress()-1)<0.012);
   if(auditWidth){
    report.axe["workflow-3-"+w]=await scan();
    if(w===1440||w===390){await p.locator("#stage-comparison").blur();await p.locator("#workflow").screenshot({path:path.join(output,"workflow-"+w+"-stage3.png")});await p.locator("#stage-comparison").focus()}
   }
   await p.keyboard.press("Home");await checkStage(0);assert.equal(await p.evaluate(()=>document.activeElement.id),"stage-synthesis");
   await p.keyboard.press("End");await checkStage(2);assert.equal(await p.evaluate(()=>document.activeElement.id),"stage-comparison");
   await p.locator("#workflow-comparison a[href='#lab']").click();await p.waitForTimeout(650);
   assert.equal(await p.evaluate(()=>document.activeElement.id),"lab");
   assert.deepEqual({state:await p.locator("#decision").getAttribute("data-state"),candidate:await p.locator("#candidate").inputValue()},before,
                    "workflow must not change the deterministic lab comparison");
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth+1),false,"post-action overflow "+w);
   assert.deepEqual(requests,[]);assert.deepEqual(errors,[]);
   report.viewports.push({width:w,height:h,fixture_ui_checks:n,overflow:false,nav_visible:true,full_overlong_text_retained:true,invalid_line_abstained:true,inert_markup:true,keyboard_variant_activation:true,mobile_decision_jump:shortcutVisible,trace_motion_observed:true,dark_focus_color:focus,unapproved_inline_script_blocked:true,workflow_stage_checks:3,workflow_exact_external_links:links.length,workflow_no_audio_or_credentials:true,workflow_keyboard_navigation:true,workflow_progress_samples:motionSamples,workflow_motion_observed:true,workflow_lab_unchanged:true,external_request_count:requests.length,page_error_count:errors.length});
   await c.close();
  }
  if(!requested||requested===1440){
   const c=await b.newContext({viewport:{width:1440,height:960},javaScriptEnabled:false});const p=await c.newPage();await p.goto(src);
   assert.equal(await p.locator("#state-word").innerText(),"Not evaluated");assert.ok(await p.locator(".noscript-note").isVisible());assert.ok(await p.locator("#replay").isDisabled());assert.equal(await p.locator(".workflow-panel:visible").count(),3);
   assert.equal(await p.locator(".workflow-step:disabled").count(),3);
   assert.ok(await p.locator("#workflow-synthesis a[href^='https://github.com']").isVisible());
   report.no_js="unevaluated lab; explicit notice; all three static workflow panels and links visible; stage controls disabled";await c.close();
  }
  if(!requested||requested===390){
   const c=await b.newContext({viewport:{width:390,height:844},reducedMotion:"reduce"});const p=await c.newPage();await p.goto(src);
   await p.locator("#replay").click();
   assert.equal(await p.evaluate(()=>getComputedStyle(document.querySelector(".trace-row"),"::before").animationName),"none");
   await p.locator("#stage-transcription").click();
   assert.equal(await p.locator("#workflow-runner").getAttribute("data-stage"),"1");
   assert.equal(await p.evaluate(()=>getComputedStyle(document.querySelector(".workflow-progress")).transitionDuration),"0s");
   assert.equal(await p.evaluate(()=>getComputedStyle(document.querySelector("#workflow-transcription")).animationName),"none");
   assert.ok(await p.locator("#workflow-transcription").isVisible());
   report.reduced_motion=true;await c.close();
  }
  report.workflows=["All 18 fixed authored controls at every viewport, untruncated overlong input with abstention, Unicode line guard, inert markup, keyboard activation, mobile decision jump, actual trace motion, hashed CSP blocks unapproved inline script, visible keyboard focus; no external requests or service calls.","Workflow: 3 stages per viewport, explicit external guide/documentation destinations inspected but not opened, local navigation and keyboard activation, actual progress motion, reduced-motion and static no-JS fallback, no audio/credential/upload controls and no changes to the lab decision."];
  const filename=requested?"browser-qa-"+requested+".json":"browser-qa.json";
  fs.writeFileSync(path.join(output,filename),JSON.stringify(report,null,2)+"\n");
  const violations=Object.values(report.axe).flat();
  assert.deepEqual(violations,[],"accessibility audit failed: "+JSON.stringify(violations));
  console.log("PASS "+chosen.length+" viewport(s), "+Object.keys(report.axe).length+" axe scans, "+report.viewports.reduce((n,v)=>n+v.fixture_ui_checks,0)+" actual authored UI checks, no external requests/errors.");
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
