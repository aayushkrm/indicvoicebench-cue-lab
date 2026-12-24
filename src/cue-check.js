/* A deliberately narrow, standalone synthetic text-field illustration.
   General clock notation and literal code handling; not speech analysis. */
(function(root) {
  "use strict";
  const checkToken = (value) => typeof value === "string" && /^[0-9]{1,32}$/.test(value);
  const reject = (reason, observed, detail) => ({state:"reject",reason,observed,detail});
  const abstain = (reason, observed=null, detail="") => ({state:"abstain",reason,observed,detail});
  const accept = (observed,detail) => ({state:"accept",reason:"same-value",observed,detail});
  const MAX_TEXT_LENGTH = 480;
  const uncertain = /\b(?:about|around|approximately|possibly|maybe|or|before|after|until|between|not|by)\b/i;
  function clean(text) {
    // Control, format, surrogate and Unicode line/paragraph separators are
    // not valid in this one-line written illustration. Limit length before trim.
    if(typeof text!=="string"||text.length>MAX_TEXT_LENGTH||/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(text)||!text.trim()) return null;
    const t=text.trim().replace(/ +/g," ");
    return /[?!]|\.\.$/.test(t)?null:t.replace(/\.$/,"").trim();
  }
  function clockValue(token,meridiem) {
    const m=token.match(/^([0-9]{1,2})[:.]([0-9]{2})$/);
    if(!m)return {reason:"unsupported-form",detail:"The illustration needs digits in an hour:minute or hour.minute token."};
    const h=Number(m[1]),min=Number(m[2]);
    if(h>23||min>59)return {reason:"invalid-range",detail:"The token is outside the valid clock-hour or minute range."};
    if(meridiem) {
      if(h<1||h>12)return {reason:"conflicting-notation",detail:"AM/PM conflicts with the supplied hour."};
      return {value:String(h%12+(meridiem.toLowerCase().startsWith("p")?12:0)).padStart(2,"0")+":"+m[2],detail:"Explicit AM or PM resolves the written hour."};
    }
    if(h===0||h>12||(m[1].length===2&&m[1][0]==="0"&&token.includes(":")))return {value:String(h).padStart(2,"0")+":"+m[2],detail:"The written clock token is unambiguous in this narrow grammar."};
    return {reason:"missing-daypart",detail:"A bare twelve-hour-compatible time can refer to either half of the day."};
  }
  function readClock(text) {
    const x=text.match(/^(.+?) at ([0-9]{1,2}[:.][0-9]{2})(?:\s*([ap]\.?m\.?))?$/i);
    if(!x)return {reason:"unsupported-relation",detail:"The illustration accepts one exact 'at' time, not a different or uncertain relation."};
    if(/[0-9]/.test(x[1]))return {reason:"extra-number",detail:"A second numeric field makes this narrow comparison uncertain."};
    return {...clockValue(x[2],x[3]),context:x[1].toLowerCase()};
  }
  function readCode(text) {
    const x=text.match(/^(.+?\b(?:code|pin|token) is) ([0-9]{1,32})$/i);
    if(!x)return {reason:"not-literal-code",detail:"A literal digit sequence is required; punctuation and leading zeroes cannot be normalized away."};
    if(/[0-9]/.test(x[1]))return {reason:"extra-number",detail:"This narrow comparison does not support a second numeric field."};
    return {value:x[2],context:x[1].toLowerCase(),detail:"A code is a literal sequence, not a numeric quantity."};
  }
  function compare(kind,reference,candidate,stipulatedCue) {
    if(kind!=="clock"&&kind!=="identifier")return abstain("unsupported-type",null,"Only these two illustrated field types are recognized.");
    if(typeof candidate==="string"&&candidate.length>MAX_TEXT_LENGTH)return abstain("text-too-long",null,"This text exceeds the comparison limit. Edit it down to 480 characters or fewer; nothing was truncated.");
    const ref=clean(reference),cand=clean(candidate);
    if(!ref||!cand)return abstain("invalid-text",null,"Enter one plain declarative text example.");
    if(uncertain.test(ref)||uncertain.test(cand))return abstain("uncertain-relation",null,"An uncertain, qualified, negated, or competing relation needs review.");
    const read=kind==="clock"?readClock:readCode,r=read(ref),c=read(cand);
    if(!r.value||r.value!==stipulatedCue||(kind==="identifier"&&!checkToken(stipulatedCue)))return abstain("reference-not-resolved",null,"The illustrated reference cannot be verified under the field grammar.");
    if(!c.value)return abstain(c.reason,null,c.detail);
    if(r.context!==c.context)return abstain("context-changed",c.value,"Text outside the typed field differs. This narrow checker cannot decide general meaning.");
    if(r.value===c.value)return accept(c.value,c.detail);
    return reject("different-value",c.value,c.detail);
  }
  const API={compare,MAX_TEXT_LENGTH};
  if(typeof module!=="undefined"&&module.exports)module.exports=API;else root.CueLab=API;
})(globalThis);
