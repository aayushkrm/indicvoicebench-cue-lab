(() => {
  "use strict";
  const $=s=>document.querySelector(s),data=JSON.parse($("#example-data").textContent),examples=data.examples;
  const title={accept:"Accept",reject:"Reject",abstain:"Abstain"};
  const descriptions={accept:"Same typed field",reject:"Typed value differs",abstain:"Not safely resolved"};
  const typeLabels={clock:"Clock time",identifier:"Literal code"};
  let selected=0,previousSignature=null;
  function scenario() {return examples[selected];}
  function replay() {
    const t=$("#trace"); t.classList.remove("pulse");
    void t.offsetWidth;
    t.classList.add("pulse");
  }
  function update(forceReplay=false) {
    const s=scenario(),input=$("#candidate"),value=input.value,result=CueLab.compare(s.kind,s.reference,value,s.cue);
    const overLimit=value.length>CueLab.MAX_TEXT_LENGTH,counter=$("#candidate-count");
    counter.textContent=value.length+"/"+CueLab.MAX_TEXT_LENGTH+(overLimit?" characters · too long; nothing truncated":" characters · comparison limit");
    counter.dataset.overLimit=String(overLimit);input.setAttribute("aria-invalid",String(overLimit));
    $("#decision").dataset.state=result.state;
    $("#state-word").textContent=title[result.state];
    $("#state-desc").textContent=descriptions[result.state];
    $("#reason-detail").textContent=result.detail;
    $("#field-trace").textContent=typeLabels[s.kind];
    $("#reference-trace").textContent=s.cue;
    $("#candidate-trace").textContent=result.observed??"Unresolved";
    $("#compare-trace").textContent=result.state==="accept"?"Values agree":result.state==="reject"?"Values differ":"Needs review";
    $("#decision-shortcut").dataset.state=result.state;
    $("#shortcut-state").textContent=title[result.state];
    $("#replay").disabled=false;
    const announcement=title[result.state]+". "+result.detail,live=$("#live-state");
    if(live.textContent!==announcement)live.textContent=announcement;
    const signature=result.state+"|"+result.reason+"|"+result.detail;
    if(forceReplay||signature!==previousSignature)replay();
    previousSignature=signature;
  }
  function loadPreset(k) {
    $("#candidate").value=scenario().candidates[k];
    for(const b of document.querySelectorAll("[data-preset]"))b.setAttribute("aria-pressed",String(b.dataset.preset===k));
    update(true);
  }
  function loadScenario(i) {
    selected=i;
    const s=scenario();
    $("#scenario-title").textContent=s.title;
    $("#field-name").textContent=typeLabels[s.kind];
    $("#reference-text").textContent=s.reference;
    $("#cue-value").textContent=s.cue;
    $("#slot-label").textContent="Example "+s.number+" / "+String(examples.length).padStart(2,"0");
    for(const b of document.querySelectorAll("[data-example]"))b.setAttribute("aria-pressed",String(Number(b.dataset.example)===i));
    loadPreset("accept");
  }
  const list=$("#examples");
  examples.forEach((s,i)=>{
    const b=document.createElement("button");b.type="button";b.dataset.example=String(i);b.className="scenario";
    const n=document.createElement("span");n.className="scenario-index";n.textContent=s.number;
    const t=document.createElement("span");t.className="scenario-title";t.textContent=s.title;
    const k=document.createElement("span");k.className="scenario-kind";k.textContent=s.kind==="clock"?"TIME":"CODE";
    b.append(n,t,k);b.addEventListener("click",()=>loadScenario(i));list.append(b);
  });
  for(const b of document.querySelectorAll("[data-preset]"))b.addEventListener("click",()=>loadPreset(b.dataset.preset));
  $("#candidate").addEventListener("input",()=>{for(const b of document.querySelectorAll("[data-preset]"))b.setAttribute("aria-pressed","false");update()});
  $("#replay").addEventListener("click",replay);
  $("#reset").addEventListener("click",()=>loadPreset("accept"));
  // Source-only authored-control closure for the illustrative coverage strip.
  // No accuracy or performance claim: these are constructed examples.
  let n=0,pass=0;
  for(const s of examples)for(const [label,text] of Object.entries(s.candidates)){n++;if(CueLab.compare(s.kind,s.reference,text,s.cue).state===label)pass++}
  $("#fixture-count").textContent=String(n);$("#fixture-closure").textContent=pass+"/"+n+" authored cases match their illustration labels";
  loadScenario(0);
})();
