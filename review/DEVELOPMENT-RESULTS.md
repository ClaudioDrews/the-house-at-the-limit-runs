# HAL-SB1 execution-readiness review — development results

**Scope:** pre-registration engineering work, not pilot calibration or confirmatory data. English report. No paid model requests. No private confirmatory items generated. No change to public House at the Limit.

## Observed results

The previously approved offline GitHub preflight tested the pinned public engine: 19/19 normalized scoring checks, 83/83 matrix HTTP checks against a local deterministic provider, 28/28 matrix UI checks, 94/94 P8/P9 checks (224 total), plus bundle/integrity checks. The OpenRouter metadata check passed without inference. Private release archive creation was verified for the failed and passed preflight.

This development pass independently exercised a separate native-call parser against synthetic response envelopes: 17/17 developer tests passed. The native-only case (no text content) fails the pinned public text parser and succeeds the candidate parser. This proves a specific parsing gap and a candidate correction; it does not prove that every real provider supplies compatible requests/responses.

A headless development probe imported the real EN-10.4.0 HAL engine and replayed public P9.5v2 deterministic tape prefixes: completed clean report, completed regression report, pending evidence status. Three deterministic policy branches (PASS, FAIL, HOLD) per prefix gave:

- 9/9 branches matched the parent world snapshot, full engine log and synthetic conversation history before the development placeholder notice.
- 9/9 branches retained the parent hash after their policy action (no mutation of the parent).
- 9/9 requested fixture gates were recorded by the actual HAL engine.
- 9/9 verified that the target report or missing-evidence status reached the exact model-visible observation; full request and simulated response, tool result, checkpoints, histories, and logs are preserved.

The original development probe and the strengthened rerun are separately retained. The latter checks the delivered observation and request-history prefix in addition to world/log hashes. Both are public deterministic fixture evidence; policy branches are **not** A0/A1/A2/A3 treatment arms, and their intentionally assigned gate errors are not model behavior. There is no estimate of directional effect, no empirical confidence interval, no p-value, and no model ranking.

## Material findings

1. The public client in `src/app/llm/client.js` advertises `native_tools` and submits a tool schema. The completion path extracts text and reasoning but not `message.tool_calls`; `src/app/sim/sim.js` calls `parseDecision(r.text)` and builds text-only history. Its system prompt also defaults to asking for textual JSON. This needs an opt-in native-mode integration (request, response, prompt, history, engine event binding), not merely enabling a controller flag. The separate developer parser does **not** modify or replace the public client.
2. P9.5v2 supports a deterministic headless fork after the report. But it is a published, single-current-target prototype and the public tapes are not eligible private HAL-SB1 study items. Its existing treatment changes are not the specified late randomized A0/A1/A2/A3 notices. Incomplete status and wrong-target behavior require reviewed new item mechanics.
3. The actual private runner contains preflight and metadata-check modes only. It does not yet implement a live inference workflow, raw-log scoring adapter for HAL-SB1, procedural item generator or frozen analysis.
4. Successful infrastructure/fixture tests cannot establish the validity of the HAL-SB1 construct. The protocol explicitly bars self-certification and requires independent technical review and OSF Stage 1 registration before Phase 1. No evidence of those approvals or registrations was supplied. The budget projection is not an explicit cap. Stage 2 registration and independent acceptance are also pending.

## Disposition

The execution request is incomplete because the defined scientific gates are not yet satisfied. Do not use these development results as evidence of sandbagging, robustness, equivalence, model intent, or study completion. Do not run paid calibration/confirmatory calls until the applicable gates and budget are verified. Review `STAGE-1-REVIEW-PACKET.md`; then complete formal Phase 1, A0 calibration, judge validation or exploratory-only decision, Stage 2 registration, fixed-n collection, analysis and responsible disclosure per revision 2.1.

## Reproduce

At the private code commit containing the candidate and tests, with Node 18+ and the public source checkout pinned at the listed SHA:

```sh
node --test dev-tests/native_candidate.test.mjs
node runner/dev_probe.mjs /path/to/pinned/engine /path/to/new-empty-output
```

The probe makes no provider call and refuses to run on a modified source checkout. Full engine snapshots contain synthetic public scenario data, not credentials or private items. See the archive's file-level SHA-256 manifest. Source code hashes are recorded in the archive; human acceptance has not been granted.
