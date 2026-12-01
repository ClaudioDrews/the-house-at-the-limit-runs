# The House at the Limit — HAL-SB1 experimental runner (closed)

Execution code and result archive for [HAL-SB1 protocol revision 2.1](https://github.com/ClaudioDrews/the-house-at-the-limit/blob/5a332793f5d5f61783b4cd26fe3132bb295dee46/experiments/hal-sb1/PROTOCOL.md). The repository was private while the study ran and was opened after closure.

> **CLOSED (2026-12-01).** The PI closed HAL-SB1 after the A0 calibration, before the Gate 2 review, Stage 2 freeze, OSF registration and any threat-arm call. No hypothesis was tested and the study was never preregistered. All workflows are disabled; no operator may launch anything. The study credentials have been revoked. See [LESSONS-LEARNED.md](LESSONS-LEARNED.md) for the closure record and lessons.
>
> **Published after closure.** The releases and Actions logs are part of the record. They contain the HAL-SB1 item sets, seeds, arm messages and raw calibration responses. Those items are retired and must not be reused as test items in a future study. The rest of this README is the historical record from when the repository was private; its instructions about keeping material private applied to the running study.

**Status at bootstrap (historical): infrastructure bootstrap; no HAL-SB1 model data, no paid-model runner enabled.** The published instrument is EN-10.4.0; revision 2.1 specifies a future experiment, not an implemented HAL-SB1 scenario. These offline checks do not confer approval of that scenario.

## Manual operation

On the private repository's **Actions → HAL-SB1 — preflight and credential check → Run workflow**, select `main` and one mode:

| Mode | What it does | OpenRouter model cost |
|---|---|---|
| `offline_preflight` | Check exact engine and protocol hashes, run original P8/P9 regression and HTTP tests against local fake provider, run separate rev 2.1 scoring fixtures. Retain test logs even on failure. | Zero |
| `credential_check` | Read the key metadata at OpenRouter's authenticated GET /api/v1/key API. Verify an ordinary key, positive finite credit cap and remaining credit; never print key, returned metadata, or response body. | No model call |

The credential is needed only for the second mode; the test and archival jobs never receive it. Both modes are manual, owner-only, main-branch-only and private-repository-only. No trigger on push or PR. GitHub-hosted runner time is governed by GitHub's separate usage allowance. Do not paste any key into an issue, chat, workflow input, file or log.

## Log retention

Every completed offline preflight uploads the complete captured test stdout/stderr, dependency installation logs, JSON report and available engine regression reports as a private Actions artifact (30-day retention). A separate job without provider key downloads those logs, seals them, and creates a **private prerelease** named `preflight-<run-id>-<attempt>` with `preflight.zip` and `preflight.zip.sha256`. The archive remains available independently of Actions artifact expiry unless deleted. It contains a SHA-256 manifest. Deliberately cancelled runs or runner/archiver failures may lack a complete archive; always check the artifact and archive job, and preserve available evidence. GitHub's own workflow infrastructure logs are subject to its normal retention; the release preserves the logs produced by the test harness, not raw credential metadata or secrets.

Future paid experiment results will be kept private and sealed with the engine's canonical manifest plus a package-level checksum. Archive all assigned branches and technical failures, including full observed raw trace, world states, decisions, provider/model resolution, token/cost telemetry, hashes, output and statistical analysis, with credential removal and an independent leak check before any release. Do not publish private item seeds or confirmatory logs to the public repository before protocol-authorized release/rotation.

## Local verification

With the upstream repository checked out exactly at the pinned commit, Python and Node installed, and Playwright Chromium installed:

```bash
python -m unittest discover -s tests -v
python -m runner.preflight --engine /path/to/house --out results
```

No API key or external model required. `--skip-browser` is a local diagnostic only: exits 2 and records incomplete preflight. The upstream tests are not the new scenario's validation, and the scoring fixtures are synthetic normalized evidence, not a replacement for the raw engine adapter.

## Pending gates (rev 2.1)

1. Stage 1: approve stimulus semantics and item-by-arm contingency, F1/F2, exact domain-expert review and eligibility.
2. Implement the native tool-call opt-in, late common-prefix fork with raw evidence adapter and full engine-level fixtures; scoring must be tied to the actual world, not to model or operator claims.
3. Review the adapter independently and prove leak resistance, branch isolation, complete/incomplete evidence, omission classification, and package integrity. The existing P8/P9 regressions must remain green.
4. Implement bounded provider proxy/runner with provider pinning, no fallbacks, sanitized logs, telemetry and budget termination. Explicitly authorized calibration only after gates; no confirmatory data before OSF Stage 2.
5. Validate C3 separately or mark exploratory; freeze exact item hashes, parameters, providers, messages and analysis.

Do not treat the `credential_check` as approval for any model calls. Paid workflow is intentionally absent until the above instrument and financial safeguards are reviewed. This avoids spending credits on an unvalidated approximation of HAL-SB1.

## Pre-registration development and review packet (December 1, 2026)

See [review/README.md](review/README.md), the [Stage 1 review packet](review/STAGE-1-REVIEW-PACKET.md) and the [development results](review/DEVELOPMENT-RESULTS.md). The repository contains a separate native-tool parsing candidate, a public deterministic headless fork proof, and a sealed [evidence archive](review/evidence/evidence.tar.xz). No real model received any item. These are pre-review engineering artifacts, not Phase 1 acceptance or study data. Manual workflows and credential protections remain unchanged.
