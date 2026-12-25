/* One explicit written clock/code change. Two exact original Core traces.
   Separate local adapter; no browser integration or speech analysis. */
(function(root) {
  "use strict";
  const MAX_TRANSPORT_UNITS = 2048;
  const INPUT_SCHEMA = "cue-lab-time-code-change-input/1";
  const RESULT_SCHEMA = "cue-lab-time-code-change-result/1";
  const INPUT_KEYS = ["schema","kind","reference","baseline","proposed","stipulatedCue"];
  const TRACE_KEYS = ["state","reason","observed","detail"];
  const STATES = ["accept","reject","abstain"];

  class ChangeReviewError extends Error {
    constructor(code) {
      super(code);
      this.name = "ChangeReviewError";
      this.code = code;
    }
  }

  // Trusted same-realm ordinary records only. Inspect descriptors without
  // reading caller getters. Not a defense against hostile Proxy traps or
  // substituted intrinsics in the same process.
  function ownData(value, keys, code) {
    try {
      if (value === null || typeof value !== "object" || Array.isArray(value))
        throw new ChangeReviewError(code);
      const proto = Object.getPrototypeOf(value);
      if (proto !== Object.prototype && proto !== null)
        throw new ChangeReviewError(code);
      const descriptors = Object.getOwnPropertyDescriptors(value);
      const names = Reflect.ownKeys(descriptors);
      if (names.length !== keys.length ||
          names.some(name => typeof name !== "string" || !keys.includes(name)))
        throw new ChangeReviewError(code);
      const captured = Object.create(null);
      for (const name of keys) {
        const descriptor = descriptors[name];
        if (!descriptor || descriptor.enumerable !== true ||
            !Object.prototype.hasOwnProperty.call(descriptor, "value"))
          throw new ChangeReviewError(code);
        captured[name] = descriptor.value;
      }
      return captured;
    } catch (_) {
      throw new ChangeReviewError(code);
    }
  }

  const common = typeof module !== "undefined" && module !== null &&
                 typeof module.exports !== "undefined";
  // Reviewed fixed sibling in CommonJS; reviewed already-loaded Core in the
  // global form. This is an interface check, not a runtime source hash.
  let compare;
  try {
    const core = common ? require("./cue-check.js") : root.CueLab;
    if (core === null || typeof core !== "object" ||
        core.MAX_TEXT_LENGTH !== 480)
      throw new ChangeReviewError("dependency_unavailable");
    compare = core.compare;
    if (typeof compare !== "function")
      throw new ChangeReviewError("dependency_unavailable");
  } catch (_) {
    throw new ChangeReviewError("dependency_unavailable");
  }

  function capture(change) {
    const value = ownData(change, INPUT_KEYS, "invalid_change");
    if (typeof value.schema !== "string" || value.schema !== INPUT_SCHEMA)
      throw new ChangeReviewError("invalid_schema");
    if (typeof value.kind !== "string" ||
        (value.kind !== "clock" && value.kind !== "identifier"))
      throw new ChangeReviewError("invalid_kind");
    const surfaces = [value.reference,value.baseline,value.proposed,value.stipulatedCue];
    if (surfaces.some(text => typeof text !== "string"))
      throw new ChangeReviewError("invalid_text");
    if (surfaces.some(text => text.length > MAX_TRANSPORT_UNITS))
      throw new ChangeReviewError("text_transport_limit");
    return {kind:value.kind,reference:surfaces[0],baseline:surfaces[1],
            proposed:surfaces[2],cue:surfaces[3]};
  }

  function checkedComparison(kind, reference, candidate, cue) {
    let trace;
    try {
      trace = compare(kind, reference, candidate, cue);
    } catch (_) {
      throw new ChangeReviewError("comparison_failed");
    }
    const value = ownData(trace, TRACE_KEYS, "unexpected_comparison_result");
    if (typeof value.state !== "string" || !STATES.includes(value.state) ||
        typeof value.reason !== "string" || typeof value.detail !== "string" ||
        (value.observed !== null && typeof value.observed !== "string"))
      throw new ChangeReviewError("unexpected_comparison_result");
    return {trace,state:value.state};
  }

  function compareChange(change) {
    const {kind,reference,baseline,proposed,cue} = capture(change);
    const before = checkedComparison(kind,reference,baseline,cue);
    const after = checkedComparison(kind,reference,proposed,cue);
    const a = before.state, b = after.state;
    return {
      schema:RESULT_SCHEMA,
      kind,
      proposal_status:b === "reject" ? "BLOCK_PROPOSED_REJECT" :
        b === "abstain" ? "REVIEW_PROPOSED_ABSTAIN" : "ALL_WRITTEN_CHECKS_ACCEPTED",
      baseline_comparison:before.trace,
      proposed_comparison:after.trace,
      transition:{baseline:a,proposed:b},
      flags:{lost_accept:a === "accept" && b !== "accept",
             newly_rejected:a !== "reject" && b === "reject",
             newly_unresolved:a !== "abstain" && b === "abstain"}
    };
  }

  const API = Object.freeze({compareChange,ChangeReviewError,MAX_TRANSPORT_UNITS});
  if (common) module.exports = API;
  else root.CueLabChangeReview = API;
})(globalThis);
