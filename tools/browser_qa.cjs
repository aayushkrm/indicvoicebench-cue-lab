/* Source-only synthetic UI regression; no external service or measured data. */
const {chromium}=require("playwright"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict"),{pathToFileURL}=require("node:url"),{createHash}=require("node:crypto");
const root=path.resolve(__dirname,".."),data=require("../data/examples.json"),src=pathToFileURL(path.join(root,"index.html")).href;
(async()=>{const b=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||undefined,args:["--no-sandbox","--disable-dev-shm-usage"]});const report={status:"authored text UI fixtures only",html_sha256:createHash("sha256").update(fs.readFileSync(path.join(root,"index.html"))).digest("hex"),browser:b.version(),viewports:[],axe:{},requests:[],pageerrors:[],workflows:[]};
try{
 const widths=[[1440,960],[1024,800],[768,960],[390,844],[320,760]];const requested=process.argv[2]?Number(process.argv[2]):null;const chosen=requested?widths.filter(x=>x[0]===requested):widths;assert.ok(chosen.length);for(const [w,h] of chosen){
  const c=await b.newContext({viewport:{width:w,height:h},reducedMotion:"no-preference"});await c.route(/^https?:\/\//,r=>{report.requests.push(r.request().url());return r.abort()});
  const pg=await c.newPage();pg.setDefaultTimeout(8000);pg.on("pageerror",e=>report.pageerrors.push(String(e)));await pg.goto(src);await pg.keyboard.press("Tab");
  assert.equal(await pg.evaluate(()=>document.activeElement.className),"skip");assert.equal(await pg.locator("#decision").getAttribute("data-state"),"accept");
  assert.equal(await pg.locator(".scenario").count(),6);assert.match(await pg.locator("#fixture-closure").innerText(),/18\/18 authored/);
  const overflow=await pg.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth+1);assert.equal(overflow,false,"overflow "+w);
  // Demonstrate all 18 fixture combinations via actual UI controls at every viewport.
  for(const [i,s] of data.examples.entries()){await pg.locator('[data-example="'+i+'"]').click();for(const k of ["accept","reject","abstain"]){await pg.locator('[data-preset="'+k+'"]').click();assert.equal(await pg.locator("#decision").getAttribute("data-state"),k);assert.equal(await pg.locator("#candidate").inputValue(),s.candidates[k]);}}
  await pg.locator('[data-example="0"]').click();await pg.locator('[data-preset="accept"]').click();
  // Explicit text edit, focus/keyboard, and animated replay verification.
  await pg.locator("#candidate").fill("The gallery shutters lock after 21:46.");assert.equal(await pg.locator("#decision").getAttribute("data-state"),"abstain");
  await pg.locator("#reset").click();assert.equal(await pg.locator("#decision").getAttribute("data-state"),"accept");
  await pg.locator("#replay").focus();await pg.keyboard.press("Enter");
  const motion=await pg.evaluate(()=>getComputedStyle(document.querySelector(".trace-row"),"::before").animationName);assert.equal(motion,"traceSweep");
  await pg.waitForTimeout(110);const transform=await pg.evaluate(()=>getComputedStyle(document.querySelector(".trace-row"),"::before").transform);assert.notEqual(transform,"none");
  if(w===1440||w===390){
   await pg.locator("#replay").blur();await pg.waitForTimeout(950);await pg.screenshot({path:path.join(root,"preview-"+w+".png"),fullPage:w===390});
   await pg.addScriptTag({path:require.resolve("axe-core/axe.min.js")});
   async function scan(){return pg.evaluate(async()=>{const r=await axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]},resultTypes:["violations"]});return r.violations.map(x=>({id:x.id,targets:x.nodes.map(n=>n.target)}))})}
   report.axe["accept-"+w]=await scan();await pg.locator('[data-preset="abstain"]').click();report.axe["abstain-"+w]=await scan();
  }
  report.viewports.push({width:w,height:h,overflow:false,all18FixtureUI:true,animationObserved:true});await c.close();}
 const reduced=await b.newContext({viewport:{width:390,height:844},reducedMotion:"reduce"});const p=await reduced.newPage();await p.goto(src);await p.locator("#replay").click();assert.equal(await p.evaluate(()=>getComputedStyle(document.querySelector(".trace-row"),"::before").animationName),"none");report.reducedMotion=true;await reduced.close();
 assert.deepEqual(report.requests,[]);assert.deepEqual(report.pageerrors,[]);assert.deepEqual(Object.values(report.axe).flat(),[]);report.workflows=["6 scenarios and 18 authored candidate states at each viewport; free text edit; reset; keyboard replay; observed staged CSS trace animation and reduced-motion; screenshots only invented data; no audio, actual provider output or external requests."];
 fs.writeFileSync(path.join(root,requested?"browser-qa-"+requested+".json":"browser-qa.json"),JSON.stringify(report,null,2)+"\n");console.log("PASS "+chosen.length+" viewport(s), "+Object.keys(report.axe).length+" axe scans, authored fixture UI states, visible trace replay, reduced motion, zero external requests/errors.");
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1});
