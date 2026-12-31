<p align="center"><b>Research &amp; education only. Not investment advice.</b></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/human-trace-v1/yuclaw-human-trace-dark.png">
    <img src="brand/human-trace-v1/yuclaw-human-trace-light.png" alt="YUCLAW logo: The Human Trace" width="220">
  </picture>
</p>

<h1 align="center">YUCLAW 10.0.0</h1>

<p align="center">
  <strong>Evidence-First Financial AI</strong><br>
  A local research workbench for cash flow, financing and source verification.<br>
  English · <a href="https://github.com/YuClawLab/yuclaw-brain/blob/main/guides/v10/FR.md" lang="fr">Français</a> · Built in Canada
</p>

<p align="center">
  <a href="https://pypi.org/project/yuclaw/10.0.0/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/yuclaw"></a>
  <a href="https://pypi.org/project/yuclaw/10.0.0/"><img alt="Python 3.10 or newer" src="https://img.shields.io/badge/Python-3.10%2B-blue"></a>
  <a href="https://github.com/YuClawLab/yuclaw-brain/blob/main/LICENSE"><img alt="Apache License 2.0" src="https://img.shields.io/badge/License-Apache--2.0-green"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#47-research-functions">47 functions</a> ·
  <a href="#ai-protection">AI Protection</a> ·
  <a href="https://yuclaw.ca/">Public research</a> ·
  <a href="https://github.com/YuClawLab/yuclaw-brain/releases/tag/v10.0.0">Release notes</a>
</p>

## Urgent post-quantum migration update

[U.S. NIST accelerated its transition timeline](https://csrc.nist.gov/News/2026/accelerating-cryptographic-algorithm-transition) on December 30, 2026. On December 11, [Canada’s OSFI urged federally regulated financial institutions](https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/osfi-expects-institutions-accelerate-post-quantum-cryptography-pqc-migration) to prioritize the highest PQC security level and prepare to replace cryptography quickly.

R3 uses ML-DSA-87 for new signed approvals, checkpoints and research packets. It separates historical verification from permission to act on a record.

**R3 source prerelease · breaking changes.** Test with a fresh key registry and a separate workspace. Isolated workflows require Linux with Landlock. Use disposable keys and fictional data only.

[**R3 release notes**](https://github.com/YuClawLab/yuclaw-brain/releases/tag/pqc-r3) · [Tagged source](https://github.com/YuClawLab/yuclaw-brain/tree/pqc-r3)

This tag previews signed records v2 in the YuClaw 10 codebase. Install from this checkout with `cryptography>=50.0`. The PyPI instructions below describe the stable build.

## YuClaw 10 overview

**Version 10** brings payment schedules, financing plans, dilution and source review into one local workspace. Analysts can compare scenarios and write a bilingual brief. Developers can use the CLI, REST API and MCP tools to trace published results back to their evidence.

## Can a company make its next payment?

A company owes **CAD 10,000** today. It has **CAD 4,000** available and expects **CAD 6,000** before the day ends. Assume it has no credit line or grace period. Does the payment clear?

| In this fictional case | Cash at the deadline | Conclusion |
|---|---:|---|
| The receipt clears before payment | CAD 10,000 | The company can pay in full. |
| The receipt clears after payment | CAD 4,000 | The company is short CAD 6,000 when payment is due. |
| Posting order is unknown | CAD 4,000 or CAD 10,000 | Check the posting order before drawing a conclusion. |

The daily totals are identical. **The posting order changes the answer.** Trace the expected receipt to its source, then check the posting time and any restrictions on the funds. If the source gives only a date, keep both scenarios in the brief and flag the posting time as an open question.

## Quick start

Use the [public site](https://yuclaw.ca/) to explore published research without installing anything. To work with your own scenarios, install the local workbench. The example below uses Python 3.12, a new directory and fictional data on macOS or Linux.

```sh
python3.12 -m venv .yuclaw-10
. .yuclaw-10/bin/activate
python -m pip install "yuclaw==10.0.0"
python -I -m v9.delta installed
```

Confirm the installed version is **10.0.0**. The Python module keeps its earlier name, `v9.delta`, for compatibility. A PyPI install can leave the wheel digest blank. To check the exact file, follow the [wheel verification steps](https://github.com/YuClawLab/yuclaw-brain/blob/main/guides/v10/README.md#install-in-a-separate-environment).

```sh
python -I -m v9.delta practice-init ./yuclaw-practice \
  --question-journey --action-sources --financing --funding
python -I -m v9.delta start ./yuclaw-practice --port 0 --profile private
```

If a step fails, stop and review the diagnostic. Otherwise, open the local address printed in the terminal. Stop the server with **Ctrl+C**.

**Try the included example.** Open **ZZ Fixture Co** (`ZZFX`) and find question `ZZFX-T1`. Follow the citations for the USD 30 payment and USD 4 service fee. With USD 40 in opening cash and no other flows, you should be able to account for the remaining USD 6. Switch to French and compare the same figures with the original quotations.

| Version 10 documentation | English | Français |
|---|---|---|
| Installation and first case | [Getting started](https://github.com/YuClawLab/yuclaw-brain/blob/main/guides/v10/README.md) | [Guide de démarrage](https://github.com/YuClawLab/yuclaw-brain/blob/main/guides/v10/FR.md) |
| Complete function reference | [47 functions](https://github.com/YuClawLab/yuclaw-brain/blob/main/guides/v10/FUNCTIONS.md) | [47 fonctions](https://github.com/YuClawLab/yuclaw-brain/blob/main/guides/v10/FONCTIONS.md) |

## AI Protection

Open **AI Protection** (*Protection IA*) before using real documents. The page distinguishes the settings you requested from the controls active in this session.

| Check | What to look for |
|---|---|
| Active profile | Confirm which restrictions the operating system applied. A local browser address alone cannot establish isolation. |
| Network access | Check whether the workbench permits a document fetch or a model request before proceeding. |
| Document reader | Check the reader available on this machine. A saved check describes an earlier run. |
| Proposed changes | Inspect the source quotation, value and unit. Review the exact change before confirming it. |

If the private profile or protected reader cannot start, keep the safeguards enabled and review the diagnostic. Platform coverage varies. See [verification and limits](#verification-and-limits) before working with sensitive material.

## 47 research functions

Expand a group to see what each function does. The entries follow the order of the [v10 reference](https://github.com/YuClawLab/yuclaw-brain/blob/main/guides/v10/FUNCTIONS.md). Availability depends on the platform, source format and evidence in the workspace.

<details>
<summary><strong>01–09 · Check AI controls and review risk</strong></summary>

| # | Function | What you can check |
|---:|---|---|
| 01 | AI Protection | Compare the requested profile with the live restrictions and the last reader check. |
| 02 | Research controls | See whether a fetch or model call is permitted. |
| 03 | Proposed facts | Check an extracted value against its quotation and meaning before accepting it. |
| 04 | Preview and confirmation | Confirm a specific action, workspace and revision. A changed amount requires a new preview. |
| 05 | Source support | Find conclusions that lose support when a source changes. |
| 06 | Private error messages | See what failed and whether anything was saved. Typed values stay out of links and diagnostics. |
| 07 | Project risk signals | Trace a potential shortfall to an obligation, period and assumption. |
| 08 | Company risk summary | Distinguish a confirmed shortfall from a risk that depends on an unresolved condition. |
| 09 | Research priorities | Identify which missing fact could change the answer and where to look for it. |

</details>

<details>
<summary><strong>10–22 · Trace cash, compare financing and test scenarios</strong></summary>

| # | Function | What you can check |
|---:|---|---|
| 10 | Payment calendar | Find the first payment that cannot be covered on time and inspect same-day timing. |
| 11 | Restricted cash | Check eligible uses, entities, dates and currencies for each balance. |
| 12 | Dated funding plans | Separate commitments, conditional draws, funded principal, repayments and interest. |
| 13 | Financing alternatives | Compare two plans over the same period and isolate the assumption that changes the result. |
| 14 | Guided cash questions | Save the question, dates and assumptions alongside the answer and its conditions. |
| 15 | Cash allocation | Trace which funds cover an obligation and how much remains available or unpaid. |
| 16 | Currency and exchange rates | Check the rate and date. An unknown rate alone cannot establish a shortfall. |
| 17 | Conversion and redemption | Compare cash obligations and share counts under each alternative. |
| 18 | Cash per diluted share | Reconcile gross cash, payments and net cash. A missing or zero denominator leaves the ratio blank. |
| 19 | Stress tests | Inspect a failing case and the range of assumptions searched. |
| 20 | Recovery options | Compare the smallest tested combinations that restore payment, including ties. |
| 21 | Required changes | Identify a change that restores payment and check the bounds of a two-receipt search. |
| 22 | Sensitivity | Compare tested values on either side of the point where the answer changes. |

</details>

<details>
<summary><strong>23–35 · Verify documents, follow revisions and recover work</strong></summary>

| # | Function | What you can check |
|---:|---|---|
| 23 | Source archive | Distinguish the event date, publication date, retrieval time and research cutoff. |
| 24 | Document reader | Locate figures in tables, inline XBRL and supported PDFs. |
| 25 | Cell citations | Check the issuer, period, currency, scale and sign of a cited cell. |
| 26 | Answer evidence | Follow a result back to the inputs, assumptions and calculations behind it. |
| 27 | Reconciliation | Bridge reporting periods and retain conflicting figures for review. |
| 28 | Events and listings | Match corporate events to the issuer, listing and effective date. |
| 29 | Change inbox | Review proposed source links before accepting them. |
| 30 | Revision impact | Preview the fields and drafts affected by a revised source. |
| 31 | Correction history | Trace a challenge, the supporting evidence and the resulting correction. |
| 32 | Research projects | Save and reopen a question with its sources, assumptions and revision. |
| 33 | Checkpoints and forks | Compare saved states and isolate changes made in a separate branch of the project. |
| 34 | Batch changes | Preview edits, identify conflicts and check recovery after interruption. |
| 35 | History recovery | Restore a backup or confirm a fresh history. Check whether an older version can read the workspace. |

</details>

<details>
<summary><strong>36–47 · Write briefs, compare Canadian ETFs, review workbooks and verify packages</strong></summary>

| # | Function | What you can check |
|---:|---|---|
| 36 | Research briefs | Keep the cutoff, sources, assumptions and open questions together in English or French. |
| 37 | Comparison board | Pin observations side by side while preserving units and missing values. |
| 38 | Review workspace | Find decisions that need human judgment and record the reasons for each outcome. |
| 39 | Canadian companies | Check the listing date, share class and trading currency. |
| 40 | Canadian ETF comparisons | Align fee periods, currency, price and net asset value before comparing funds. |
| 41 | ETF exposure | Estimate holdings overlap and indirect exposure with dated coverage and gaps. |
| 42 | Funding workbooks | Export a plan and preview returned changes to editable and protected cells. |
| 43 | Question workbooks | Trace mapped inputs in a template-1 model update while preserving the original file. |
| 44 | Scenario calculator | Enter amounts in the selected language and correct ambiguous values without losing the draft. |
| 45 | Reference packages | Verify a received package and reproduce a supported result offline. |
| 46 | Installation and identity | Identify the installed build by its digest and create a practice workspace. |
| 47 | Language switch | Review the same revision in English or French while preserving quotations, names and values. |

</details>

## Verification and limits

- **Platform coverage.** Testing is strongest on ARM64 Linux. Two Mac PDF checks, native Excel round trips, independent review and a user comprehension study remain open.
- **How to read the results.** A date without a time can leave a cutoff unresolved. Missing exchange rates, fractional shares and incomplete holdings can change a comparison. Scenario searches cover only the ranges shown.
- **Corrections.** You can inspect the record of a citation challenge. Some challenges require the command line.
- **Upgrades.** Back up the workspace before opening it in v10. Older versions cannot read the new research history. To roll back, restore the earlier application with its matching backup and keep newer work separately. A refused start can write a diagnostic to the workspace.

Current package version: `10.0.0` · [PyPI](https://pypi.org/project/yuclaw/10.0.0/) · [Release files and checksums](https://github.com/YuClawLab/yuclaw-brain/releases/tag/v10.0.0) · [Changelog](https://github.com/YuClawLab/yuclaw-brain/blob/main/CHANGELOG.md)

## Public research and developer tools

The [public research site](https://yuclaw.ca/) publishes dated evidence and validation results. The local workbench keeps your projects in a workspace you choose. Check the data dates on each page before comparing it with a saved case.

| Task | Where to start |
|---|---|
| Inspect a filing or signal | [Today’s evidence](https://yuclaw.ca/todays_evidence.html) · [Forward tracking](https://yuclaw.ca/validation.html) · [Research ledger](https://github.com/YuClawLab/yuclaw-trust) |
| Review a sector | [Semiconductors](https://yuclaw.ca/etf_evidence.html) · [Technology](https://yuclaw.ca/xlk_evidence.html) · [Canadian resources](https://yuclaw.ca/canada_resources.html) |
| Reproduce a result | [Validation Lab](https://yuclaw.ca/validation_lab.html) · [Protocol registry](https://github.com/YuClawLab/yuclaw-brain/blob/main/registry/protocols.jsonl) · [Replication log](https://yuclaw.ca/replication.html) |
| Assess the evidence | [Evidence Scoreboard](https://yuclaw.ca/evidence_scoreboard.html) · [Methodology](https://yuclaw.ca/methodology.html) · [Weekly note](https://yuclaw.ca/weekly_note.html) |
| Build an integration | [API discovery](https://yuclaw.ca/capabilities.json) · [Evidence index](https://yuclaw.ca/evidence_index.json) · [MCP](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/openclaw.md) · [AI builder guide](https://yuclaw.ca/for_ai_builders.html) |

For developers, start with [architecture](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/architecture.md), [machine-readable documentation](https://yuclaw.ca/llms.txt) and the [signal schema](https://yuclaw.ca/schemas/SignalSnapshot.v1.json). The MCP server exposes `why`, `memo`, `events`, `lens`, `universe`, `validation` and `verify`.

### Check a claim from the command line

After installation, use the bundled snapshot to inspect a sample filing. The result is an Evidence Passport. Look at the matched evidence, time period and support limits before citing it.

```sh
YUCLAW_CORPUS=snapshot yuclaw check-claim --ticker NVDA --accession 0001045810-26-000019
```

For a local replay, run `yuclaw replay-lab docs/replay/lab_replay_bundle.json` from the repository root. The dated transcript below uses a specific bundle. A later refresh can change the results. To cite a packet, use its `CITATION.txt` and the event IDs in the accompanying CSV files.

<details>
<summary><strong>CLI examples and exit codes</strong></summary>

Some commands need a [local research backend](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/v4/backend_setup.md).

```bash
yuclaw --help                      # Command list with one-line descriptions (also -h, help)
yuclaw why TICKER                  # Composite signal + ranked evidence w/ SEC source URLs
yuclaw check-claim --text "..."    # Evidence Passport — deterministic claim check (also --ticker/--type/--date-range/--accession)
yuclaw replay TICKER --date DATE   # Point-in-time signal at end of date
yuclaw replay-lab                  # Reproduce the Validation Lab from the public bundle
yuclaw validation                  # In-sample event validation + forward tracking ledger
yuclaw events --ticker SU --since 2026-05-01   # Accepted-events export (derived data only)
yuclaw lens canada --lens XEG      # Lens summary-card data as JSON (same numbers the page renders)
yuclaw export --lens GDX --format csv          # Lens events export; --page builds the evidence packet
yuclaw memo --ticker SU --days 30  # Evidence memo — grounded, citation-verified, linted (docs/usage.md)
yuclaw verify TICKER --date DATE   # Verified Research Ledger integrity check
```

See [worked examples](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/usage.md) and the [five-minute tour](https://yuclaw.ca/tour.html).

**Public signal vocabulary:** `STRONG_BULLISH`, `BULLISH`, `NEUTRAL`, `WATCH`,
`WEAKENING`, `NEGATIVE_EVENT`, `BEARISH_WATCH`, `RISK_ALERT`.
There is no `SELL` or `SHORT` label — these are research classifications, not trade directions.

Exit codes are `0` for success, `1` for a negative result, `2` for a usage or validation error and `3` for an unsupported environment. These codes apply to the `yuclaw` CLI.

</details>

<details>
<summary><strong>Recorded output from YUCLAW 10.0.0</strong></summary>

<!-- CLI-TRANSCRIPT BEGIN -->
Transcript produced from the release-candidate wheel `yuclaw-10.0.0-py3-none-any.whl` (yuclaw 10.0.0, Python 3.12) by `tools/cli_transcript.py`; the `replay-lab` run uses the documented local-bundle path. Every command ran with `YUCLAW_CORPUS=snapshot`: `check-claim` answers from the corpus snapshot bundled in the wheel and never looks for a research node (without that setting, a host that reaches a research node answers from it and its passport has no `corpus` block). No date: release verification compares this block byte-for-byte with a fresh transcript of the final artifact, made the same way.

```text
$ yuclaw --version
yuclaw 10.0.0
[exit 0]
```
```text
$ yuclaw --help
yuclaw 10.0.0 — evidence-first financial research CLI (research and education only; not investment advice)

usage: yuclaw <command> [args]   ·   yuclaw <command> --help

commands:
  brief            evidence brief (legacy v3 helper)
  cascade          supply-chain cascade view for a ticker (deterministic, evidence-backed)
  challenge        structured challenge bound to an exact artifact + claim id; dispositions keep the original finding (v7)
  check-claim      Evidence Passport — deterministic claim check (--text, --ticker/--type/--date-range, --accession)
  decision         document-use receipt bound to an exact packet manifest digest; export needs permission (v7)
  demo             3-minute guided offline journey — zero config, no backend
  events           accepted-events export (derived data only)
  evidencebench    score EvidenceBench predictions against a supplied item set (--items; rubric v1 exact, v2 candidate; stdlib-only) (7.0.1)
  export           lens events export (--format csv|json; --page builds the evidence packet)
... (18 more lines)
[exit 0]
```
```text
$ yuclaw check-claim --text "NVDA reported an insider sale in May 2026"
{
 "status": "SOURCE_MATCHED",
 "claim_as_parsed": {
  "ticker": "NVDA",
  "type": "INSIDER_SELL",
  "accession": null,
  "date_range": null
 },
 "misses": [],
 "matched_evidence": "<5 object(s)>",
 "corpus": {
  "mode": "offline_snapshot",
  "snapshot_generated": "2026-08-06T01:06:08.732897+00:00"
 },
 "...": "<10 fields total; not_advice line present: True>"
}
[exit 0]
```
```text
$ yuclaw check-claim --ticker NVDA --accession 0001045810-26-000019
{
 "status": "SOURCE_MATCHED",
 "claim_as_parsed": {
  "ticker": "NVDA",
  "type": null,
  "accession": "0001045810-26-000019",
  "date_range": null
 },
 "misses": [],
 "matched_evidence": "<1 object(s)>",
 "corpus": {
  "mode": "offline_snapshot",
  "snapshot_generated": "2026-08-06T01:06:08.732897+00:00"
 },
 "...": "<10 fields total; not_advice line present: True>"
}
[exit 0]
```
```text
$ yuclaw check-claim --accession 0001045810-26-000019
{
 "status": "SOURCE_MATCHED",
 "claim_as_parsed": {
  "ticker": "NVDA",
  "type": null,
  "accession": "0001045810-26-000019",
  "date_range": null
 },
 "misses": [],
 "matched_evidence": "<1 object(s)>",
 "corpus": {
  "mode": "offline_snapshot",
  "snapshot_generated": "2026-08-06T01:06:08.732897+00:00"
 },
 "...": "<10 fields total; not_advice line present: True>"
}
[exit 0]
```
```text
$ yuclaw replay-lab docs/replay/lab_replay_bundle.json
Replay bundle built 2026-11-03 00:01 UTC from source commit 7b589fe49c34
Ledger repo: https://github.com/YuClawLab/yuclaw-trust @ 1fe93268f070

[forward] 113 rebalance periods, window ['2026-05-20', '2026-11-02']
  spread top_minus_bottom   mean/period -0.00201  p=0.420243  n=113  CI95=(-0.006965303331336137, 0.0028352404604716688)
  spread top_minus_universe mean/period -0.00141  p=0.293686  n=113  CI95=(-0.004016106076934278, 0.0012482683823353156)
  IC  1d mean -0.012654426897603774 NW-p=0.592682 T=118 dates
  IC  5d mean -0.03229454513014569 NW-p=0.315836 T=114 dates
  IC 20d mean -0.10877520492980405 NW-p=0.0202081 T=99 dates
  market-model vs_universe alpha/period -0.00142 beta 1.01 p=0.295201 n=113
  market-model vs_spy alpha/period -0.00113 beta 0.89 p=0.415866 n=113
[in_sample] 13 rebalance periods, window ['2026-02-18', '2026-05-18']
  spread top_minus_bottom   mean/period +0.00553  p=0.685718  n=13  CI95=(-0.019365001701843236, 0.030789287070102277)
  spread top_minus_universe mean/period +0.00586  p=0.496075  n=13  CI95=(-0.009809033927242129, 0.02165172551022834)
... (12 more lines)
[exit 0]
```
<!-- CLI-TRANSCRIPT END -->

</details>

<details>
<summary><strong>Research methods and historical limitations</strong></summary>

Forward tracking began on May 20, 2026. Read the observation count and uncertainty beside each result. The in-sample series was reconstructed after the fact. An outage from June 26 through July 3, 2026 left price-derived inputs at June 25 closing values while snapshots continued. Those historical records remain unchanged.

For the dated methods and limitations, see [backfill methodology](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/methodology/backfill.md), the [Validation Lab protocol](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/methodology/validation_lab.md) and the [comparison notes](https://github.com/YuClawLab/yuclaw-brain/blob/main/COMPARISON.md).

<!-- LOOKAHEAD-CANONICAL BEGIN -->
In-sample look-ahead statement. The in-sample replay rows (signal dates 2026-02-18
to 2026-05-13, evidence window 2026-02-18 to 2026-05-17) were built from evidence
events extracted by one language model, Meta Llama 3.1 70B Instruct (served
locally as yuclaw-llm-70b), whose published pretraining cutoff is December 2023
(Meta model card). Form 4 events in the window come from a deterministic XML
parser with no language model. The earliest in-sample date is about 26 months
after that cutoff, so no filing text in the window could have been seen in
training: there is no parametric look-ahead from the filings themselves, and the
model's general market knowledge also ends before the window begins. The replay
engine flags any as-of date before 2024-07-01 as inside the model's training
window; no in-sample date triggers it. In-sample results nonetheless remain a
replay reconstruction, not a live record: the scoring design was finalized in May
2026, after the window it is replayed over, market-layer components read
approximated inputs, and no in-sample signal was exposed to external challenge in
real time. In-sample results are therefore treated as systematically optimistic
and educational only; the forward record (signal dates from 2026-05-20) is the
look-ahead-free record.
<!-- LOOKAHEAD-CANONICAL END -->

</details>

<!-- REPLICATION-SENTENCE-CANONICAL BEGIN -->
Designed for reproduction from published artifacts. One affiliated external-machine reproduction recorded; unaffiliated replications: 0.
<!-- REPLICATION-SENTENCE-CANONICAL END -->

## Project and earlier versions

<details>
<summary><strong>Mission, vision and research principles</strong></summary>

<!-- MISSION-VISION-CANONICAL:BEGIN -->
<h1 align="center">YUCLAW</h1>

<p align="center">
<b>Evidence-First Financial AI</b><br>
The Science Trust Layer for Financial AI.
</p>

<h2 align="center">Evidence before answers.</h2>

> Financial AI normally gives you an answer.
>
> **YUCLAW gives you the evidence** — what was known, when it was known, what it can support, what it cannot, and whether the conclusion survived.

### Mission

**Make financial AI accountable to evidence.**

- **Trace every claim** to the filing it came from.
- **Lock every method** before the data arrives.
- **State every conclusion’s limits.**
- **Keep every result** — including the ones we wished had come out differently.

A public, hash-linked record, built to be recomputed by anyone.

### Vision

**Become the Science Trust Layer for Financial AI.**

The evidence infrastructure that AI systems, researchers, and institutions use to decide what deserves to be believed.

### How we work

| Principle | Practice |
| :--- | :--- |
| **We don’t ask you to trust us.** | We give you the hash. |
| **We don’t predict.** | We register, compute once, and disclose. |
| **We don’t hide the days we were wrong.** | We chain them. |

### What you get

| For | What you get |
| :--- | :--- |
| **Analysts** | The evidence behind every label, and the label’s limits. |
| **Builders** | Machine-readable receipts — passports, endpoints, and a registry you can walk line by line. |
| **Institutions** | A record that can be audited without asking us. |

---

> *Statistics is one instrument. Evidence is the foundation. Science is the discipline.*
>
> *AI is the market. Trust is the product. Accountability is the mission.*

<p align="center">🍁 <b>Built in Canada</b></p>
<!-- MISSION-VISION-CANONICAL:END -->

</details>

<details>
<summary><strong>Earlier workflows · local workbench, research briefs and verification packets</strong></summary>

The [v8 manuals](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/guide/v8/README.md) and [v9 brief guide](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/guide/v9/README.md) cover earlier workflows. For historical command-line documentation, see the version 5 PDFs in [English](https://yuclaw.ca/YUCLAW_User_Guide.pdf) and [French](https://yuclaw.ca/YUCLAW_Guide_Utilisateur_FR.pdf).

## v8 — the local workbench and its four modules

`yuclaw.ca` is the **research-content site**. The v8 **workbench** runs **on your own
computer** — it binds to `127.0.0.1` and uses a local workspace. For this workflow, there is no hosted service and no account.
It traces one financial commitment from an exact source passage through a **typed, frozen claim**, its revisions, exact calculation,
history and review to an **export that a fresh workspace re-verifies**. Four modules work on the same records:

| Module | In plain words |
|---|---|
| **SHD** — Distillation Shield | Protected evidence intake: a bundle is admitted only with another administrator's signed approval for its exact bytes, and it is parsed inside a restricted worker. |
| **EVO** — Evolution Evidence Audit | Records what changed in an AI system (model, code, tools, memory, data, runtime, grader, evaluation data) and decides which earlier evidence still applies. |
| **COM** — Research Commons Guard | A fair, bounded review queue: one task per duplicate group, admission limits, review budgets, disputes kept. |
| **PRC** — Independent Practice | Attempt first, then compare: one preserved attempt before the comparison opens; assistance and exposure are declared, not hidden. |

```bash
pip install yuclaw
yuclaw workbench selftest                                  # checks this installation in a temporary fictional workspace (no test tools needed)
yuclaw workbench principals init --workspace ~/yuclaw-ws   # optional: roles for the four modules; prints the first administrator's credential once
yuclaw workbench serve --workspace ~/yuclaw-ws             # then open http://127.0.0.1:8765   (Ctrl-C stops it)
yuclaw workbench guide                                     # the full guide, from the package (the same text as the link below)
```

In the browser: load a fictional example on the Workspace page, follow its seven steps, build the export, then verify it in a second,
fresh workspace ([v8 operator guide](https://github.com/YuClawLab/yuclaw-brain/blob/main/v8/workbench/resources/OPERATOR_GUIDE.md); full manuals: [User Guide (EN)](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/guide/v8/YUCLAW-v8-User-Guide-EN.md) · [Guide utilisateur (FR)](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/guide/v8/YUCLAW-v8-User-Guide-FR.md)). `python -m v8.workbench …` is the same program.

**Status: experimental, local, owner-operated.** Including the modules activates nothing — no role, approval, budget or study exists
until you set one up. Protected SHD admission needs **Linux with Landlock**; on macOS, Windows or a kernel without it that one route
stays closed. No independent security review has been performed, and there has been no user study: human
benefit is PENDING. What has and has not been demonstrated is on the [evidence scoreboard](https://yuclaw.ca/evidence_scoreboard.html),
under its own as-of time.

## v9 — research briefs with traceable AI assistance

A **brief** is research text whose individual sentences can be inspected for the exact source passage, the frozen v8 claim
version and the registered calculation they rest on, how the text was produced, what changed since, and which checks could
or could not be run. It runs locally beside the v8 workbench; the complete journey needs no API key, model download or hosted
service. Five independent answers per statement — byte integrity, recorded origin, issuer trust, substantive support, time
scope — are never merged into a score. Introduced in 9.0.0 (see the CHANGELOG for the release state).

```bash
yuclaw workbench brief example --workspace ~/yuclaw-workspaces/research   # fictional fixture → the acceptance brief (EN; --lang fr)
yuclaw workbench brief show --workspace ~/yuclaw-workspaces/research --brief brf-… --statement 3
yuclaw workbench brief export --workspace ~/yuclaw-workspaces/research --brief brf-…
yuclaw workbench brief verify ~/yuclaw-workspaces/research/exports/bpk-….zip --workspace ~/yuclaw-workspaces/fresh
yuclaw workbench brief guide --lang fr                                     # packaged quick start, both languages
```

Guides, schema reference and migration note: [docs/guide/v9/](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/guide/v9/README.md). Deferred, not in 9.0: live provider
generation/detection connectors, a local entropy-controlled sampler, detector calibration campaigns. Detector reports can be
imported and inspected; NOT_DETECTED never proves human authorship, and no detector score is a percentage of AI-written text.

## v7 — check → reproduce → challenge → document use (outsider verification, offline)

The packet commands below run offline. The outputs below were recorded on the 7.0.0 candidate checkout (operator runs; **not** outsider receipts); the commands are unchanged since, and the manifest digest is different for every later tree.

```
$ yuclaw packet build ./yuclaw-packet --source <checkout>
[packet] built ./yuclaw-packet: 10 files, source <sha>; verify with: yuclaw packet verify ./yuclaw-packet
$ yuclaw packet verify ./yuclaw-packet
[packet] SUCCESS — manifest b89617e9735ecd5d…; exact bytes verified and published Lab statistics/ledger roots reproduced from the frozen bundle; not an outsider receipt, not a research interpretation
$ # after one byte of an artifact is changed:
[packet] MISMATCH — manifest b89617e9735ecd5d…; first discrepancy: byte mismatch at docs/capabilities.json: expected 96beff4fa51b4f91…/3341 B, observed 4c2a56369d42a623…/3341 B
```

- `yuclaw check-claim …` now returns `support_limits` — source match, temporal eligibility, replay status and `research_interpretation: NONE` — plus an explicit unsupported-conclusion sentence ("a coverage statement, not a finding that the claim is false").
- `yuclaw challenge --store <private> create …` records a challenge bound to an exact artifact (type, sha256, byte length) and a claim id; a `RESOLVED` disposition must name a tested **revised** artifact and never erases the original finding.
- `yuclaw decision --store <private> record …` records a research decision (investigate further / discard / request evidence) bound to a packet manifest digest; export needs explicit permission.
- `yuclaw receipts --store <private> …` imports an attempt, verifies artifact bytes, records a designated review and derives counts. Primary counts are **qualified attempts** (failed and inconclusive retained); successful attempts are reported separately; package evidence (wheel, sdist) is separate from site checks; program-wide exact-artifact evidence is separate from a release's exact-target evidence (bound to an independently supplied target manifest, UNBOUND until then). A submission can describe an outcome; it cannot award itself qualification. `yuclaw receipts --store <private> explain <receipt id>` answers "why did this count / not count?" with reason codes; `yuclaw receipts --store <private> history a.json b.json` compares two published scoreboard snapshots (additions, supersessions rendered CORRECTED in their original window, disposition changes, per-window and absolute movement).
- The **Evidence Scoreboard** (`evidence_scoreboard.html`, `/receipts/scoreboard.json`, REST `/v1/receipts/scoreboard`, MCP `get_evidence_scoreboard`) shows witnesses, pilots, replications, audits, refusals, packet uses and challenges with their counting definitions. Zero and pending are real states; no trust score is computed. Registration of the receipt program is pending (owner decision), so counts are unwindowed.

</details>

## Disclaimer

YUCLAW is open-source research and educational software. It is **NOT financial advice,
investment advice, or a recommendation to buy, sell, or hold any security.** All signals,
scores, and analyses are generated by automated AI models and may contain errors.

Past performance does not guarantee future results. Trading involves substantial risk of loss.
You are solely responsible for your own investment decisions. Consult a licensed financial
advisor before making any investment.

YuClawLab, its contributors, and affiliates accept no liability for any losses arising from use
of this software.

For educational and research purposes only. See
[docs/methodology/backfill.md](https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/methodology/backfill.md) and
[DISCLAIMER.md](https://github.com/YuClawLab/yuclaw-brain/blob/main/DISCLAIMER.md) for the long-form versions.

[Apache License 2.0](https://github.com/YuClawLab/yuclaw-brain/blob/main/LICENSE) · [YuClawLab](https://github.com/YuClawLab) · [All releases](https://github.com/YuClawLab/yuclaw-brain/releases) · [Quick start](#quick-start)
