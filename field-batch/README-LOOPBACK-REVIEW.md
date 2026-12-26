# Loopback review tool · one fixed written intent

A small, runnable **local HTTP reference** for where a voice application could request a written preflight review. It checks three complete caller-provided written candidate fields against the independently fixed invented fee, tagged clock and civil-date intent in the first `all-retained` [workflow example](voice-pipeline-examples.json). The baseline, route, reference and stipulations are pinned local source; a caller cannot supply or override them. No action is authorized by any result.

## Try three real local requests

From the repository root, using trusted POSIX Python 3.12+ (standard library only):

```sh
python -I -S -B field-batch/loopback_review_tool.py --demo
```

This opens three separate ephemeral IPv4 listeners on `127.0.0.1`, each accepts one actual HTTP request from the local Python client, and each closes. All three send different literal authored candidate surfaces for the **same** fixed intent (no canned case IDs). The first retains all values, the second changes the fee by one paisa and omits the clock daypart, the third retains the fee but omits the daypart. Reject takes precedence over unresolved.

| Actual HTTP status | Fee / clock / date | Existing gate's proposed status |
|---|---|---|
| 200 | ACCEPT / ACCEPT / ACCEPT | ALL_WRITTEN_CHECKS_ACCEPTED |
| 200 | REJECT / ABSTAIN / ACCEPT | BLOCK_PROPOSED_REJECT |
| 200 | ACCEPT / ABSTAIN / ACCEPT | REVIEW_PROPOSED_ABSTAIN |

HTTP 200 means a written review completed, **not** that the proposal passed, that the full meaning was established, or that an action may proceed. The demo exits 0 only when all three actual exchanges and expected results match. No external API or mock response is used in this loopback demonstration.

## Call it yourself once

Use only the invented example; do **not** supply actual call data, personal information or credentials. In one terminal:

```sh
python -I -S -B field-batch/loopback_review_tool.py --serve-once
```

It prints `PORT <decimal>` once, takes at most one connection within 30 seconds, closes the listening socket immediately after accept, and exits after that connection. There is no default command, fixed public port, background service or persistent data store. No arbitrary bind address, file path, reference or route argument is supported.

In another terminal on the **same computer**, enter the printed port when asked (the example uses only Python's standard HTTP client):

```sh
printf 'Port printed by this one-shot tool: '
IFS= read -r port
python -I -S -B - "$port" <<'PY'
import http.client
import json
import sys

port = int(sys.argv[1])
body = json.dumps({
    "schema": "cue-lab-loopback-review-input/1",
    "fee": "The booking fee is eighty six Indian rupees and seven paise.",
    "clock": "कार्यशाला का आरंभ समय [h12]: 5:42 pm।",
    "date": "Workshop enrollment date [DMY]: 06/09/2032."
}, ensure_ascii=False).encode("utf-8")
client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
try:
    client.request("POST", "/review", body=body,
                   headers={"Content-Type": "application/json"})
    response = client.getresponse()
    print(response.status, response.read().decode("ascii"))
finally:
    client.close()
PY
```

The exact decoded output for this complete example is HTTP 200 and:

```json
{"schema":"cue-lab-loopback-review-result/1","review_only":true,"action_authorized":false,"proposal_status":"ALL_WRITTEN_CHECKS_ACCEPTED","decisions":{"fee":"ACCEPT","clock":"ACCEPT","date":"ACCEPT"}}
```

For another request, explicitly start a new one-shot process. Do not retry failed delivery automatically.

## Exact local contract and limits

- Only HTTP/1.1 `POST /review` with `Host: 127.0.0.1:<actual port>`, `Content-Type: application/json` and canonical positive decimal `Content-Length` up to 8192 bytes. CRLF headers up to 4096 bytes including the delimiter; header names are unique case-insensitively. Optional ordinary `Accept`, `User-Agent`, `Accept-Encoding` and `Connection: close` headers are allowed (no request/response compression or content negotiation). Other headers, including transfer/content encodings, Expect, Origin and authentication/cookie headers, are refused. No CORS, chunked framing, proxy support, keep-alive or pipelining. The declared length bounds the one accepted HTTP message, not every future TCP byte; a second request is never processed.
- The UTF-8 JSON object has exactly the four members in the example, with no duplicate decoded keys, nested values, BOM, numbers, trailing JSON or alternative schema. Each candidate field must be a nonempty, non-whitespace-only string of at most 512 code points, without Unicode control/format/surrogate characters or line separators. Characters are preserved, not repaired, inferred, trimmed or normalized. Unsupported values/context in otherwise eligible lines follow the original gate's narrow written abstention rules. The caller must independently supply each complete line; this interface does not establish source provenance, completeness of real-world intent, or hearing.
- The tool reads the exact two fixed, hash-pinned sibling sources, constructs the original change-set with only the three proposed surfaces replaced, and invokes the unchanged [bounded gate](README-GATE-STDIN.md) comparison once. The existing gate independently loads its pinned comparators. It validates ordered identities, the baseline Accept states, comparison/transition states and aggregate status. The response exposes only fixed schema/status/flags and three enumerated states. It never echoes candidate strings, original traces, typed values, hashes, caller keys, raw headers, peer address or exception details. It performs no reminder, payment, booking, external send or database action.
- One total 3-second request-read deadline and one 3-second response-write deadline. Completed review returns HTTP 200; malformed request/body/host/framing 400; wrong route 404; method 405; missing length 411; body cap 413; media type 415; header cap 431. Refusals return the same fixed envelope with `proposal_status: "REQUEST_REFUSED"` and `decisions: null`. A read timeout is HTTP 408; local read/source/gate failure is HTTP 500 where a response can be written, both `LOCAL_FAILURE` and null decisions. Disconnected/reset peers or local write failures may get no complete response; treat partial or absent output as failure, not a result. The process never retries or accepts a second connection. `--serve-once` exits 0/10/11 for locally completed response writes carrying all-A/block/hold reviews respectively, 2 for a request refusal, or 3 for local failure (including response delivery failure detected by the process). A successful local send is not proof of receipt by a remote peer.
- No arbitrary request contents are logged; only the ephemeral port and, for local/argument failures, fixed diagnostics are printed. No file writes or credentials are required by the tool. A trusted local operator, checkout/ancestors, interpreter and OS are assumed. Other local processes can reach a loopback listener: this is **not authentication, TLS, a hardened general HTTP server, deployment guidance or a comprehensive network-security boundary**.

## Why this shape for voice tools?

Sarvam's public [Voice Agents HTTPS tool](https://docs.sarvam.ai/voice-agents/build/tools/https-tool) describes calling JSON webhooks during a conversation. Its [data-validation tool](https://docs.sarvam.ai/voice-agents/build/tools/data-validation) already covers format/reference checks, and [test overview](https://docs.sarvam.ai/api-reference/tests/overview) covers transcript AI-judge evaluation. The distinct, narrower application seam here is an independently authored shared intent with the existing explicit written Accept/Reject/Abstain gate and no action authority, exposed via a local JSON request/reply.

**Do not configure the hosted service to call this localhost URL.** This is a local reference for developers, not a published HTTPS endpoint, a configured/tested Sarvam agent, an actual model call, platform mock-mode integration, or a recommendation to transfer call data. No provider, deployment, account, API key, audio, transcript, retention claim or measured service/model result is involved. Hosting, authentication, TLS, source and consent policy, safe application-specific intent creation and independent context review would require separate engineering and authorization.

The [release verifier](../docs/RELEASE_VERIFICATION.md) runs separate actual loopback-only HTTP tests with invented inputs, including original gate parity, malformed/framing/refusal/no-echo and local source/I/O fault methods. It does not test a provider or public network endpoint.

