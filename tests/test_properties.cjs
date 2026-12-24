/* Exhaustive constructed arithmetic/notation and literal digit-string cases only. */
'use strict';
const assert=require('node:assert/strict');
const {compare}=require('../src/cue-check.js');
const counts={clock:{accept:0,reject:0,abstain:0},identifier:{accept:0,reject:0,abstain:0}};
const pad=n=>String(n).padStart(2,'0');
const canon=m=>pad(Math.floor(m/60))+':'+pad(m%60);
function explicit(m,sep=':',style='upper',gap=' '){
 const h=Math.floor(m/60),min=m%60,ap=h<12?'AM':'PM';
 const mer=style==='dot'?ap[0].toLowerCase()+'.m.':style==='lower'?ap.toLowerCase():ap;
 return ((h%12)||12)+sep+pad(min)+gap+mer;
}
function check(kind,ref,cand,cue,expected,caseId){
 const out=compare(kind,ref,cand,cue);
 assert.equal(out.state,expected,caseId+': '+cand+' ref '+ref);
 if(expected==='accept')assert.equal(out.observed,cue,caseId);
 if(expected==='reject')assert.notEqual(out.observed,cue,caseId);
 counts[kind][expected]++;
}
const q='The gallery shutters lock at ';
for(let m=0;m<1440;m++){
 const value=canon(m),ref=q+explicit(m)+'.';
 for(const [sep,style,gap] of [[':','upper',' '],['.','dot',' '],[':','lower',''],[':','dot',''],['.','upper',' ']]){
  check('clock',ref,q+explicit(m,sep,style,gap),value,'accept','explicit'+m);
  check('clock',ref,q+explicit((m+1)%1440,sep,style,gap),value,'reject','changed-minute'+m);
  check('clock',ref,q+explicit((m+720)%1440,sep,style,gap),value,'reject','changed-daypart'+m);
 }
 const h=Math.floor(m/60);
 check('clock',ref,q+value+'.',value,h<10||h>12?'accept':'abstain','bare-canonical'+m);
 const ambiguous=((h%12)||12)+':'+pad(m%60);
 check('clock',ref,q+ambiguous+'.',value,'abstain','bare-twelve-hour'+m);
 check('clock',ref,q+explicit(m).replace(/:[0-9]{2}/,':60')+'.',value,'abstain','invalid-minute'+m);
}
const prefix='The parcel locker PIN is ';
for(let n=0;n<10000;n++){
 const val=String(n).padStart(4,'0'),ref=prefix+val+'.',changed=String((n+1)%10000).padStart(4,'0');
 check('identifier',ref,ref,val,'accept','exact'+n);
 check('identifier',ref,prefix+changed+'.',val,'reject','changed'+n);
 check('identifier',ref,prefix+'0'+val+'.',val,'reject','added-zero'+n);
 check('identifier',ref,prefix+val.slice(0,2)+'.'+val.slice(2)+'.',val,'abstain','punctuation'+n);
 if(n<1000)check('identifier',ref,prefix+String(n)+'.',val,'reject','removed-zero'+n);
}
console.log(JSON.stringify({status:'PASS',scope:'synthetic parser arithmetic and format closure only, not measured speech or model quality',counts,total:Object.values(counts).flatMap(Object.values).reduce((a,b)=>a+b,0)},null,2));
