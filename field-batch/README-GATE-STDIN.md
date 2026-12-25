# Script-change gate · bounded JSON stdin

Use the same [typed script-change gate](README-GATE.md) from a local build pipeline without writing Python. Supply one explicitly typed change set; receive its **unchanged complete report JSON**, with a process exit indicating the proposed written-check status. This is a separate optional transport, not a new comparator, speech measurement, automatic rewrite, release decision or API call.

## Try it

Run from the trusted repository root on POSIX, using a supported Python interpreter. The shell owns input/output redirection, not the adapter. Keep any local files or reports outside the verified source tree.

~~~sh
python -I -S -B field-batch/gate_stdin.py <<'JSON'
{"schema":"cue-lab-script-change-gate-input/1","rows":[
 {"id":"fee","route":"inr_numeric","reference":"The booking fee is INR 73.04.","baseline":"The booking fee is INR 73.04.","proposed":"The booking fee is INR 73.05."}
]}
JSON
~~~

The report's `proposal_status` is `BLOCK_PROPOSED_REJECT` (exit 10); inspect the row's original baseline and proposed comparison traces and route transition counts. For a pre-existing local file, the same command accepts shell stdin redirection (`< change-set.json`). No arguments or path flags are accepted. Check the exit code and complete JSON before consuming a result; errors never become acceptance.

| Exit | Written-check outcome | Output |
|---:|---|---|
| 0 | All proposed written checks accepted | Full report |
| 10 | At least one proposed rejection | Full report |
| 11 | No rejection, at least one proposed abstention | Full report |
| 2 | Malformed invocation, JSON or change set | Fixed stderr code; no report |
| 3 | Local I/O, source integrity or comparison/output failure | Fixed stderr code best effort; no report before write |

On a failed stdout write, partial bytes may exist even with exit 3; discard them. There is no write retry or atomic delivery promise. The accepted outcome only means the configured narrow written checks accepted, not permission to deploy or synthesize. It says nothing about what speech actually preserves.

## Input, trust and failure boundaries

The [exact transport policy](POLICY-GATE-STDIN.md) describes the limits and diagnostics. One finite noninteractive strict UTF-8 JSON document, up to 1 MiB, depth up to 8 and at most 4,096 structural punctuation characters outside strings. Duplicate decoded keys at any depth, BOM at the beginning, floats/exponents/nonfinite numbers and integer tokens over ten digits (sign excluded) are refused. JSON booleans and null are not coerced; the existing gate's exact row rules and caps apply unchanged. Escaped string codepoints follow CPython JSON semantics (including lone escaped surrogates); no sanitization, normalization, truncation or route inference. Output is compact ASCII-escaped JSON plus LF, at most 1 MiB, serialized from the unchanged original report. No raw input or original exception is echoed in error diagnostics. Successful reports retain original caller IDs and traces; do not assume anonymity.

The adapter checks and loads only the exact fixed sibling gate source, once after JSON parsing, then delegates to that gate's existing source checks and its one v2 call. Trust the checkout ancestors, POSIX operating system, Python interpreter and standard library. The documented isolated Python flags do not make an OS sandbox or protect against malicious same-user code; no wall-time or EOF deadline on pipes is guaranteed. There are no arbitrary file paths, environment/key reads, credentials, network requests, subprocesses or browser operations in the adapter.

## Verify the local transport

From the trusted repository root:

~~~sh
python -B -m unittest discover -s field-batch -p 'test_gate_stdin.py' -v
~~~

The 19-method separate suite exercises 14 fixed raw successful cases with exact direct-gate stdout parity, 62 predeclared refusals, and 18 boundary recipes: actual subprocess/FD and fixed-source checks, single-call and mocked failures, representative 64-row and aggregate text-budget replay. The original gate, v1 and v2 scopes remain unchanged. The [release verifier](../docs/RELEASE_VERIFICATION.md) runs these nineteen methods and the separate one-method [fixed voice-workflow recipe](README-VOICE-PIPELINE.md), with both exact test module names. All examples and checks are invented written or transport controls. They are not performance claims, measured recognition, human listening or live service tests.
