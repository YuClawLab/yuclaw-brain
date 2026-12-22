# Changelog

All notable changes to YUCLAW. Format follows [keepachangelog](https://keepachangelog.com/en/1.1.0/).

## [10.0.0] — 2026-12-22

Research and education only. No investment advice.

### Local research workbench

- Follow a payment through eligible cash, restrictions, foreign exchange and dated funding. Compare financing, conversion and dilution scenarios. See which assumptions change an answer.
- Trace figures to archived sources, review revisions, reopen checkpoints and prepare bilingual briefs. Examine dated Canadian company and ETF holdings information.
- Preview workbook changes, switch between English and French and check how the current profile handles external requests.
- Run the workbench with `python -m v9.delta`. The module name is retained for compatibility. Both source and wheel distributions include the workbench and declare the spreadsheet dependency.

### Compatibility and limits

Keep a pre-upgrade backup. Older readers cannot open the new research history format. A refused start can create a diagnostic in the workspace. Native Excel returns, two Mac PDF checks, human comprehension and independent review remain outstanding. See the [English guide](guides/v10/README.md) or [guide en français](guides/v10/FR.md) for current limitations. The 9.1.0 review exception applied only to that version.

## [9.1.0] — 2026-10-15

Research and education only. Not investment advice.

- Replay verification now rejects missing daily roots, changed core expected statistics and forward scores that do not match ledger leaves. Numerical reproduction, bundle integrity and externally pinned provenance have separate outcomes. Existing anchor gaps remain disclosed.
- A complete-history research export validates the manifest and UTC cutoff, produces CSV and exact JSON, and reports descriptive units. A capped preview is refused as a complete source.
- Current research pages correct the earnings-comparison example, the cohort direction, the event-hash claim and the SEC-source scope. Earlier packets retain their bytes and receive a hash-bound limitations correction.
- Future snapshots preserve nominal component weights. The Why generators expose stored confidences and effective contributions where available, and mark missing historical inputs rather than reconstructing them without evidence. Event counts, distinct filings and event-family concentration are reported separately.
- Prospective SourceLock admission rejects unsupported earnings-beat/miss comparisons and non-finite confidence. This changes future admission criteria and requires a deployment record before a new evaluation window. Historical classifications and results are preserved.
- English/French researcher onboarding links to the published v9 workflow. Mobile tables have focusable scroll regions. The viewport gate validates HTTP status and served bytes, opens disclosure panels, and tests actual keyboard scrolling.
- Spark integration (2026-10-14): the per-day public ledger files are left byte-for-byte unchanged by the nightly rebuild when their root and entries are unchanged (only new days are written), so an externally recorded file hash keeps matching; the research-corrections staging runs after the weekly note, the last page the nightly writes, so every current page carries its responsive regions and a repeated staging pass changes nothing.
- Prospective SourceLock R10 is registered as a dated addendum under the Science Trust umbrella protocol (`docs/methodology/sourcelock_r10_admission_change_v1.txt`: applies from the deployment date of this release — the registered addendum names it by its preparation number 9.0.1, renumbered 9.1.0 by the owner on 2026-10-15 with the registered bytes unchanged; lexical and structural, not entailment; no historical event reclassified). The research-start page states the change in English and French.
- Release tooling: the 9.x notes composer accepts 9.1.0 as a minor release of the 9.0 line with a tracked change list (the patch definition — defect repairs only — is not widened); Gate #15 binds to a decision record for exactly the released version — the 9.0.0-only exception is not carried. The published 9.0.0 bytes, tag and records are unchanged.
- Replay verifier: every floating-point sum is correctly rounded (`math.fsum`) in the packaged and the standalone verifier, and p-values are printed at six significant digits (the verification tolerance), so the transcript is byte-identical on Python 3.10 through 3.13 (the builtin sum changed its algorithm in 3.12 and the last bits of lgamma differ between interpreter builds; the publisher's floor-runtime transcript check caught the drift). The verification itself is unchanged. The release-state gate 5 treats a registered append to the protocol chain (base bytes a prefix of the candidate chain) as what it is — not a historical rewrite.

9.1.0 is a minor release of the 9.0 line: it adds the `research-export` command and the prospective SourceLock R10 admission rule and corrects research verification and public evidence text; the 9.0.0 feature scope (F1–F5) is kept. The 9.0.0 release-policy exception is not extended to it: Gate #15 stands at MANUAL_REVIEW under the owner's explicit 9.1.0-only exception of 2026-10-15, disclosed verbatim in the release notes. No historical return series, ledger root, registry chain, mission or vision is revised. No human study or backup feature is introduced.

## [9.0.0] — 2026-10-13

Research & education only. Not investment advice.

### YUCLAW 9.0.0 — candidate: research briefs with traceable AI assistance

- Briefs: short financial research texts whose individual sentences are bound to an exact UTF-8 byte span, to the specific frozen v8 claim version they use and to a registered calculation; six statement roles describe function, not correctness. `yuclaw workbench brief …` (the same program as `python -m v9.brief …`) and the `/brief` pages of the local workbench.
- Sentence inspector: four areas — sources and calculations, how the text was produced, changes, checks — and five independent answers per statement (byte integrity · recorded origin · issuer trust · substantive support · time scope) that are never merged into a score or a confidence percentage.
- Composer: deterministic bilingual templates (guidance change; numerical comparison; explicitly unresolved interpretation) over a stable, digest-identified evidence snapshot; typed amounts, currencies, units, bases, periods, accessions and quotations are protected slots; the relative change is the one rounded quantity and states its rule (−5 / 115 × 100 ≈ −4.35 %, half-even, two decimals, exact fraction kept). Imported drafts are a separate route; their sentences start unassessed and are linked by byte offsets.
- Revisions: every save is a new immutable version with a parent, a transform record and its own bindings; a parent's checks never carry to a child's bytes; a changed protected fact invalidates the statement and opens a review item; a deterministic re-rendering binds the other language fully, an entered translation records its provenance and is never sent to a provider. A corrected v8 source or an amended claim marks exactly the statements whose recorded dependencies reference it; earlier exports stay valid historical snapshots.
- Provenance records: generation receipts, detector reports and calibration records are imported through a bounded parser, bound to the exact text view and tested span, and kept apart by origin (operator assertion · connector observation · issuer-signed statement). Signature validity, issuer trust under this workspace's own roots, revocation and payload binding are four separate answers; execution, signal (only when COMPLETED) and calibration applicability (only in an enrolled, authenticated record's own scope) are separate dimensions.
- Portable verification: a readable static HTML brief (no script), JSON records and a `yuclaw.brief-packet/1` zip that a fresh workspace verifies without the author's database, declaring every check separately (VERIFIED · FAILED · NOT_RECOMPUTABLE · REPORT_ONLY · UNSUPPORTED · NOT_APPLICABLE); rights filtering withholds excerpts, prompts and raw responses whose disclosure is not established; keys, secrets and local paths never travel.
- Measurements: operation identifiers, attempts, retries, outcomes and durations are recorded from the first run with their definitions and missingness; a methods/limitations appendix is generated from the records.
- Storage: a separate append-only, digest-chained sidecar (`<workspace>/v9/brief.jsonl`) bound to the v8 workspace identity and journal tip; the v8 journal is never appended to. Measured with the PUBLISHED 8.0.1 client (PyPI wheel, digest verified) on a copy of a v9-written workspace: status, export and verification succeed, every file under `v9/` stays byte-identical, and a v8 read on a workspace without a sidecar creates none (`tools/yuclaw_v9_compat_801.py`). Same operation-identifier rules as v8 (a retry with the same content is a duplicate, different content is a conflict); torn-tail recovery; bounded orphan cleanup that never deletes a referenced object.
- Documentation: packaged bilingual quick start (`yuclaw workbench brief guide --lang fr`), guides, schema reference and migration note under `docs/guide/v9/`; installed self-check `yuclaw workbench brief selftest`.

### Not changed, not claimed
- The v8 workbench, its four modules, its export format and the v8 user guides are unchanged. The v8 command surface is unchanged.
- No live provider generation or detection connector, no local entropy-controlled sampler, no detector calibration campaign: explicitly later work. No watermark endpoint, parameter, key or provider capability is invented. Primary evidence is never altered to carry a watermark.
- NOT_DETECTED never proves human authorship; a detector score is not a percentage of AI-written text; a watermark establishes neither identity, ownership, responsibility nor factual accuracy; a local receipt is neither legal compliance nor an independently anchored timestamp.
- Gate #15 (user comprehension test): MANUAL_REVIEW — the requirement is not satisfied; the owner accepted an explicit release-policy exception for 9.0.0 only (recorded verbatim in `v9/policy/gate15_release_requirement.json` and in the release-policy record), which is not carried to any later release; the 8.x removal does not apply; no human comprehension study was run, scheduled or recruited and none is claimed. The owner's decision, verbatim:
  "2. OWNER RELEASE-POLICY EXCEPTION — GATE #15, 9.0.0 ONLY — For 9.0.0 only, I accept an explicit release-policy exception for Gate #15. The human comprehension requirement is not satisfied; Gate #15 remains MANUAL_REVIEW and must not be represented as passed. The human study is not authorized and must not be run, scheduled or recruited. Disclose this exception verbatim in the release-policy record and public release notes. This exception applies to 9.0.0 only. It is not carried to any later release."
- Human benefit: PENDING. No independent security review. Backup functionality is cancelled: no backup, restore or drill exists.
- Fictional fixture only in every example and test; no market data, no historical research record.

## [8.0.1] — 2026-09-21

Research & education only. Not investment advice.

### YUCLAW 8.0.1 — patch: defect repairs and clearer entry points

Software, site-generation and documentation changes only. No statistic, estimator, threshold, protocol registration, universe promotion, activation or research-chain line changed; the 8.0.0 scope is unchanged. Releases 6.0.0 … 8.0.0 are preserved.

- Validation Lab: every sentence that states a number, a direction or a sample size is now derived from the same figures as the tables and the public replay bundle. Three hand-typed sentences had gone stale: they said a forward 5-day IC of +0.09, a 20-day IC positive on every observed date and 2,847 ledger leaves, while the tables and the bundle showed −0.0277, −0.0399 with 43% positive dates, and 7,192 leaves. A negative or non-significant result is never worded as positive, and insufficient data is said to be insufficient. No statistic, estimator or threshold changed.
- Command line: when the research backend cannot be reached, `cascade`, `replay`, `validation`, `memo` and `why` say so and exit 3. `cascade` no longer prints "no cascade" for a database it could not ask: a confirmed zero-event answer, the bundled demo fixture and an unreachable backend are reported as three different things, in text and in JSON. The explicit `YUCLAW_CORPUS=snapshot` mode is unchanged.
- Workbench: an operation identifier reused with different content is answered with a clear refusal page (HTTP 409) on every form, including export verification, which used to drop the connection. Identical retries still record nothing twice; a damaged journal keeps its own fail-closed page.
- Finding v8: `yuclaw workbench …` starts the local workbench (the same program as `python -m v8.workbench …`). `yuclaw --help`, the README, the package description and the homepage explain the workbench and the SHD / EVO / COM / PRC modules in plain words, with the route from installation to an export re-checked in a fresh workspace. The website is the research-content site; the workbench runs on the reader's own computer, binds the loopback address only and needs no account.
- Self-check: `yuclaw workbench selftest` runs from the installed package alone, in a temporary fictional workspace, with the real code and the packaged examples' recorded results. Where no isolation backend passes its live probe it reports the protected SHD route as closed and confirms that it is closed; it never reports an admission that did not happen.
- Website: the homepage title and footer carry the release version (they still said v7.0.1) and the version gate now reads titles. The current v8 guide is the primary guide link; the earlier PDF guides are labelled as history with their real length (12 pages, not six). The EvidenceBench page gives the installed scorer as the current instruction, states code, rubric status, item sets, registration and what has been checked separately, computes its question-echo control on the release's own items (rubric v1 credits an echo on T1; candidate rubric v2 rejects it — one negative control, nothing more) and publishes the weekly item-set lineage: 872 items on 2026-09-11 and 750 on 2026-09-18 are two different weekly sets. The Universe Explorer's filters have labels and its sortable headings are keyboard-operable buttons that announce the sort order.
- Coverage endpoint: `/coverage.json` is the one shared Evidence Coverage file that the homepage, Explorer and the Why pages are rendered from, and each of those surfaces names the instance it was rendered from (as-of time and source digest). Since 2026-09-15 the nightly refresh rewrote that file on every run but left it out of the commit it published: the public endpoint stayed at the 2026-09-15 instance while the published surfaces named later ones (2026-09-18 when this was found). The refresh now commits the file together with the surfaces bound to it, the deploy check waits for it like every other artifact, and a new test runs the refresh's own commit selection in a disposable repository and checks a fresh clone. The file belonging to the published surfaces was rebuilt by the unchanged projection code from the source instance those surfaces name; no coverage value, statistic or method changed.
- Release preflight: the release-state derivation now reads the research database through sessions that cannot write and runs the repository test suite against a disposable database it creates for the run; a check that would write to the research database is not run unless the owner allows it for that run, and a missing disposable database is reported as not run rather than falling back. Each check's record names its command, its database environment and the candidate commit; no credential is recorded.
- Research-chain gate (U350 isolation): the check now inspects the existing database configuration and stops on any difference instead of re-creating roles, schemas, tables or permissions before testing; its positive control writes one row that carries the run's own identity and removes exactly that row in the same transaction, leaving every other row untouched. An unexpected success or an unexpected error class fails the gate and is rolled back.
- Machine-readable name: `former_name` stays in `/capabilities.json` as a deprecated compatibility alias and now says so (`former_name_status`); it is not a product claim.
- Status, stated once: the workbench and its four modules are experimental, local and owner-operated; including the modules activates nothing; protected SHD admission needs Linux with Landlock; no independent security review has been performed; there has been no user study — human benefit PENDING. Built in Canada.

### Not changed, not claimed
- Gate #15 (user comprehension test): requirement removed by the owner for v8 releases — not a pass. Human benefit: PENDING. No independent security review. bubblewrap, macOS and Windows isolation are not verified; SHD admission there stays closed.
- The bundled check-claim snapshot still dates from 2026-08-06 and is not live data; the README transcript says so.

## [8.0.0] — 2026-09-21

Research & education only. Not investment advice.

### YUCLAW 8.0.0 — the source-to-export commitment workbench (local, owner-operated)

**New: `python -m v8.workbench serve`** — a loopback-only browser workbench that traces one financial commitment through seven visible steps: 1 Source → 2 Typed claim → 3 Comparison → 4 Calculation → 5 History → 6 Adjudication → 7 Reproducible export. Plain HTML forms, no scripts, one append-only digest-chained journal per workspace; a second, fresh workspace verifies any export through the browser. Everything in 7.0.1 continues unchanged.

- Source: the exact passage is registered with its availability time, kept apart from the workspace's observation time and the local action time. A bounded command-line ingestion tool (allow-listed hosts, https only, bounded body) keeps the original bytes and digests; the record it writes is registered in the browser as pasted data, and a replayed registration never duplicates a source. A request to the SEC carries the operator's own `SEC_USER_AGENT` setting — required, never defaulted: without a usable value the tool stops with the setup step before any request is sent, and the value appears in no record, export or message. Excerpt bytes travel in an export only under rights that allow it; otherwise the reference and digest travel alone.
- Availability corrections: a wrong availability time is corrected with a linked, append-only event — prior and corrected values, reason, evidence reference, actor label and the server's own action time — never by editing the registration, the passage, a digest, an observation time, a frozen claim or an adjudication. A correction applies to as-of views from the time it was recorded; an earlier cutoff keeps what the record held and lists it as a later correction, so later knowledge is never shown as known earlier. The recorded result stays where it was; the corrected view and what needs review are shown beside it, a correction never makes a retrospective record contemporaneous, an out-of-date submission is refused, and exports carry the registration and the whole chain for a fresh workspace to check and recompute. Exports without a correction are unchanged.
- Typed claim (`CommitmentClaim.v1`): currency, unit, scale, metric, accounting basis, fiscal period with explicit dates and resolution rule are mandatory; a missing or incompatible field blocks the freeze with every reason listed. Freezing is one-way; a revision, a corrected source or a withdrawal is a new event and the original is never rewritten.
- Comparison and calculation: original and revised ranges side by side, or INCOMPARABLE with its reasons; the disclosed outcome is evaluated against each compatible range separately, in exact decimal arithmetic with visible inputs, formula, rule and source links. In the packaged fictional example the original target (110–120 million) and the revision (105–115 million) are each IN_RANGE for an actual of 112 million; the two results are separate and no accuracy improvement is inferred. A currency, scale, basis or period mismatch never produces a pass; a missing outcome stays unresolved; a withdrawal is not a miss.
- History and adjudication: as-of replay at any cutoff, where later information is never shown as known earlier; reviewer label, rule, evidence, reason and conflicts are recorded, and a label that differs from the computed result must be flagged disputed and stays visible. Reviewer names are attribution labels, not authenticated identities.
- Research notes: an unresolved question or explanation, the next evidence needed, a reason and an actor label on a frozen claim; a correction is a new linked note; a note never changes a claim or its result.
- Dataset coverage: one row per frozen claim derived from stored records, a deterministic snapshot identity, retained earlier snapshots with an explicit difference, a machine-readable view and a dataset snapshot export that a fresh workspace re-derives row by row. A packaged data dictionary and dataset card state coverage, annotation rules, source restrictions and prohibited interpretations; quality estimates are not available.
- Scientific report and replay: a bounded science journal (a JSON event list) is replayed through the packaged kernel — paired binary-probability predictions scored by Brier improvement with a sequential evidence value under a frozen family-wise error budget — or refused with a specific reason (for example monetary ranges supplied as probabilities). Every replay is recorded, exported and recomputed in a fresh workspace.
- Reproducible export and verification: schema, claim versions, source references and digests, events, method, results, notes, dataset rows and scientific records; the canonical research digest excludes the export identifier and time. Verification reads the archive in memory within fixed bounds, refuses unsafe member names, re-derives every digest and recomputes every result; a changed payload is MISMATCH and an unknown format is UNSUPPORTED. A research export is not a publication (publication eligibility is shown separately as NOT ELIGIBLE) and not a backup.
- Operation: a refused form returns with its reasons and the entries kept; every field is labelled, tables scroll inside the page at phone width, focus is visible and the seven steps link to their sections; an in-app Help page lists every function and shows the packaged startup and operator guide (isolated research and fresh verification workspaces, start and stop, interrupted-write recovery). These were checked by automated browser inspection; no human study, screen-reader session or accessibility review was performed.
- Four modules on the same claims, sources and journal (**Modules** page; setup: `python -m v8.workbench principals init --workspace …`, which prints the first administrator's credential once — after that every page needs sign-in, and capabilities for administration, submission, review and practice are separate; signing in shows which local credential acted, not identity or qualification):
  - **SHD — Distillation Shield**: a bundle is admitted only with an approval signed by an administrator other than its submitter for its exact bytes, evidence digests, one purpose and this workspace, checked again at the moment the decision is committed; archive extraction and parsing run in a restricted worker (bubblewrap where it can start, otherwise Landlock with a seccomp filter and resource limits) that is used only after a live probe on the host shows its file, network and process denials — with none available the route stays closed; results are typed fields with fixed codes, evidence text stays inert, and byte integrity, authority approval, factual adjudication (never assessed) and release permission (none) are separate answers. No independent security review has been performed.
  - **EVO — Evolution Evidence Audit**: versions of an AI system's eight parts recorded as measured, declared, unknown or not applicable; evidence reuse decided on the administrator-configured dependency closure, protocol, authority state and validity, with reasons; built-in evaluation jobs on an immutable snapshot that refuse changed files; failures open until an authorized evidence-backed resolution; historical cutoffs by recorded time. It audits and controls no deployment.
  - **COM — Research Commons Guard**: one review task per exact duplicate group of compatible claim contracts and known source roots with every contributor retained; authenticated admission limits; review budgets and a separate practice reserve decided under the workspace lock; leases, rollover, aged holds, oversized escalation, recorded overrides, visible overruns; disputes only by a reviewer or administrator, with appeals — quarantine is a handling state, not a finding of misconduct. The queue comparison is a labelled simulation.
  - **PRC — Independent Practice**: a frozen task, truthful assistance and exposure declarations (every answer accepted and labelled), one preserved attempt committed before the server-held comparison opens, provenance shown, reflection, reviewer feedback, local follow-up due-states, scoped private export. Not confidential from the host administrator, the curator or outside help; the records cannot prove authorship, comprehension or improved ability, and no study was run.
  - Hardening found by the V8-016 verification work: uploads without their closing delimiter, with a field given twice, with more than 32 parts or with fewer bytes than declared are refused before anything is stored, and a stalled client is cut off by a socket timeout; a CSRF field with non-ASCII bytes is a wrong token instead of a dropped connection; private objects, keys and the credential registry get a synced directory entry before the event that names them; module pages show control and bidirectional-override characters of untrusted text as visible `\uXXXX`; the restricted worker's descriptor limit is part of the required live probe; COM treats identical passage bytes and authorized declared aliases as one source root; the operator guide states the command line's host-operator authority.
  - The module pages are connected: a claim, submission, decision, version or session already chosen is carried to the next step by a link, a list or the object's own row, with its version shown, instead of being typed again; new identifiers and digests from outside the workspace are still typed, every decision stays an explicit button, and every carried reference is checked again on the server (a claim amended meanwhile is refused as a stale selection). An export preview writes nothing.
  - Module evidence packets verify in a fresh workspace: events re-hashed into the journal skeleton, views recomputed, signatures judged against the receiver's own trust roots (an unknown signer stays unknown; current authorization is unknown offline; nothing is imported), truncation detected against a separately held checkpoint. New dependency: `cryptography` (Ed25519 signatures).
- Boundaries: binds 127.0.0.1 only; Host, Origin, session and CSRF checks on every write, a null Origin is refused; pages are not cached; source text and imported packets render as inert text and are never executed, opened or fetched.
- `yuclaw check-claim`: `YUCLAW_CORPUS=snapshot` answers from the corpus snapshot bundled in the distribution only — no research node is looked for, whatever database settings the host carries — so the passport is reproducible on every host; the README transcript and its release checks run this way. Unset (or `auto`), corpus resolution is unchanged: a reachable research node first, the bundled snapshot otherwise. Any other value is a usage error (exit 2).

### Evidence and its limits
- Real data: one issuer's quarterly guidance (Microchip Technology, Q1 FY2026 net sales) was replayed RETROSPECTIVELY on real sources as a behaviour demonstration. The issuer is NOT ELIGIBLE under the recorded selection criteria and no dataset product is claimed. The original source states 1.020 billion at the low end where the revision describes the prior range from 1.025 billion; the discrepancy is preserved as stated. The actual, 1.0755 billion, is outside both recorded ranges. The press-release excerpts are withheld from exports under their rights class.
- Every adjudication and note in the release evidence was recorded by the automated journey runner as a simulated test action; there was no human review and no user study. Human benefit: PENDING.
- Gate #15 (user comprehension test): the requirement was removed by the owner for v8 releases on 2026-09-16; no human comprehension study was run and none is claimed — not a pass. The automated consumer-posture check is retained.
- Backup creation and restoration are not provided in 8.0.0. Restore not demonstrated. Research exports and release artifacts do not establish disaster recovery.
- Modules SHD / EVO / COM / PRC are included in the distribution (owner scope decision 2026-09-20). Including them activates nothing: no principal, trust root, approval, budget, reviewer, study or deployment control exists until the local operator sets one up, and SHD admission stays closed on a host without a working restricted worker. External evidence that does not exist: an actual human effort comparison, a qualified independent task reviewer or learning result, an independent security review, an authorized external deployment integration. Deferred beyond 8.0.0: CTL, RES, RND, full RIV, full ACT, the real-user pilot, multi-tenancy, managed accounts and billing.

### Unchanged
- Protocol registry, research chain, statistics, estimators, thresholds and every 7.0.1 surface. Every proposed activation stays INACTIVE. Releases 6.0.0, 6.0.1, 7.0.0 and 7.0.1 are preserved.

## [7.0.1] — 2026-09-15

Research & education only. Not investment advice.

### YUCLAW 7.0.1 — patch: public-QA corrections (six reproduced defects and three content observations)

Software and data-presentation changes only. No statistic, estimator, threshold, protocol registration, universe promotion, activation or research-chain line changed.

- Coverage consistency (QA-01): Evidence Coverage is computed once per build and published as ONE shared artifact (`/coverage.json`, bound by as_of + sha256); the homepage, Explorer HTML/JSON and Why HTML/JSON read that artifact and embed its identity. Cause of the defect: surfaces rendered from different generations of a moving artifact (the homepage rendered before the nightly's coverage refresh). New gate: same-metric values joined on ticker + metric + identity across every surface; expected ticker set from the bound universe artifact.
- Complete evidence history (QA-02): `/why/{TICKER}.json` declares its 100-object collection a PREVIEW with typed metadata (scope, returned, total available, cap, ordering with tie-breaker, oldest returned availability, build id, completeness); the complete per-name history ships as `/why/{TICKER}.history.json` (WhyHistory.v1) bound to one build by `/why/history_manifest.json`; the as-of recipe answers INCOMPLETE from a preview, and COMPLETE / COMPLETE_EMPTY / OUT_OF_RANGE from the complete source, filtering by recorded availability. New gate: history completeness.
- EvidenceBench (QA-03/04): the scorer ships in the package (`yuclaw evidencebench score <predictions.json> <model> --items <items.jsonl>`, stdlib-only, exit codes 0/2/3, item-set identity bound into every result). Rubric v1 is reproduced exactly and its limitation disclosed: T1 credit is lexical (token overlap ≥ 0.5 or accession occurrence), so a question echo scores 1.0 on accession-quoting items; v1 items and results stay byte-identical and do not measure groundedness. Rubric v2 is a CANDIDATE structured-fact contract (accession + event type + keyed numeric facts, question tokens excluded, contradictions score 0; bounded lexical/numeric matching, not semantic verification); no v2 item set exists because its prospective registration (a research-chain append) has not been adopted; no pooled leaderboard across versions.
- Excerpt quality (QA-05): shared detector rules; corrections are separate annotations (`/evidence/excerpt_corrections.json`, ExcerptCorrection.v1) that retain the original excerpt and hash — the hash authenticates the original bytes only; corrected display text carries its own digest and date; XBRL-context excerpts carry a confirmed flag, not invented prose. Scan basis at correction time: 3,586 unique public objects, 68 detector hits, all verified against primary documents (43 corrected display excerpts, 25 confirmed flags, 0 unverified). The forward extractor gate R9 ships OFF; activating it for live extraction is a registered methodology step, not this release.
- Responsive tables (QA-06): Explorer and Validation Lab tables sit in keyboard-focusable horizontal scroll regions; new viewport gate at 390 px and 1440 px over every current public route (archived pages reported untested, never rewritten).
- Content: obsolete product wording removed from current copy (compatibility field retained, frozen schemas untouched) with a brand-avoid claims scan; Signal Review states its actual availability (no contact channel invented, no intake); freshness stamps read "Data through X; generated at Y UTC." per artifact, naming the last completed U.S. trading day only when true.
- Publisher (private): served-byte verification by expected hash and length with no size floor; the download-verification stage writes its evidence record and a completion entry and resumes on matching evidence.

### Unchanged
- Protocol registry: byte-identical to 7.0.0 (no line added). Gate #15 stays MANUAL_REVIEW / NOT SATISFIED; the human study remains deferred. Outsider receipts produced: 0. Every proposed activation stays INACTIVE.

## [7.0.0] — 2026-09-14

Research & education only. Not investment advice.

### YUCLAW 7.0.0 — check → reproduce → challenge → document use

**Receipt engine** (`v3/receipts/`): four separated records — submission, artifact observation from actual bytes, reviewer decision bound to the exact receipt digest, and a typed public export. A submission can describe an outcome; it can never award itself qualification, verification or authority. Qualification is derived; primary counts are qualified attempts (failed and inconclusive retained), successful attempts are reported separately; package evidence (wheel, sdist) is kept apart from site/endpoint checks; program evidence (legacy log, prefix-bound) is kept apart from exact-release evidence. Registration is pending — counts are unwindowed and shown as such.

**Offline verification packet** (`yuclaw packet build` / `yuclaw packet verify`): the permitted public artifacts with a SHA-256 + byte-length manifest, instructions and limitations; verify recomputes bytes first and then runs the existing replay on the packet's own frozen bundle, reporting the first actionable discrepancy. An operator's verify is not an outsider receipt.

**Journeys**: `yuclaw check-claim` now carries `support_limits` (source match, temporal eligibility, replay status, research interpretation = none) and an explicit unsupported-conclusion response; `yuclaw challenge` records artifact- and claim-bound challenges whose resolutions must name a tested revised artifact; `yuclaw decision` records document-use receipts bound to a packet manifest digest (export needs permission).

**Evidence Scoreboard** (`/evidence_scoreboard.html`, `/receipts/scoreboard.json`, REST `/v1/receipts/scoreboard`, MCP `get_evidence_scoreboard`): witnesses, pilots, replications, audits, refusals, packet uses and challenges with their counting definitions; zero and pending are real states; no composite score.

**Program materials (proposals, not adopted)**: outsider receipt program specification; Gate #15 formative-study kit; Phase-C prospective protocol draft; A2 estimand requirements; Phase-5 decomposition contract; note snapshot proposal; ladder readiness tool; ETF class candidate validator; nightly status adapter (not activated).

**Unchanged scientific states**: Gate #15 MANUAL_REVIEW; Gate #16 GREEN with the affiliated-operator disclosure; Phase 6 STRUCTURE_PRINTED, N_eff PENDING; C6 DESCRIPTIVE, Layers 2–10 gated; U350 Phase A shadow only; calendar supported through 2027-12-31.

### Candidate repairs (V7-004-V3, before release)
- `yuclaw packet verify`: manifest structure checked before any read; replay target must be a listed INCLUDED artifact; traversal, absolute paths and symlinks in any component (manifest, artifact root, artifacts) refused at the read boundary; the replay runs on a private copy of the verified bytes; provenance (`--trusted-manifest`) reported separately from integrity — origin is UNVERIFIED unless an independent identity is supplied.
- Receipt store: reviewer designation belongs to each appointment (role + credential + policy); legacy shared-Boolean files migrate to HELD (never inferred real); observations must bind the receipt's exact artifact and cannot be forged FULL; reviewer credentials via `--token-file` / `--token-fd` / no-echo prompt (a `--token` argument is refused).
- Counting: checked registration record `{protocol_id, anchor, registered_at, policy_version}`; records are never reassigned to another protocol; pre-registration (including same-day) and pre-anchor attempts are excluded from the prospective floor but stay visible; corrections cannot move an attempt forward.
- Challenges: CONFIRMED/REFUTED/RESOLVED need a reviewer appointment; RESOLVED needs the revised artifact's actual bytes plus a structured verification result. Decisions: context checked (private scalars). Scoreboard: public boards are checked before REST/MCP/site serve them; invalid or synthetic files are UNAVAILABLE, not zero.
- Gate #15: candidate protocol with a fixed claim, scoring key, fixed N=5 denominator and generated materials manifest (unadopted; gate stays MANUAL_REVIEW on current evidence).
- P1/P2 increments (V7-005): full-ladder validation on fixtures incl. a U550 path; addendum-driven ETF classification with corrections; note-snapshot coordinator proven on a disposable PostgreSQL 16 (opt-in, contract v3 stays the default); typed A2 requirements interface; Phase-C protocol schema checks with no default threshold; Phase-5 contribution anatomy reader and command; nightly-status preview; sentinel lifecycle model and proposal; capacity assessment tool; commercial/governance pack; Form-4 fixture-backed integration against a disposable PostgreSQL 16.
- Trading calendar: official NYSE 2028 full closures and 13:00 ET early closes registered with source attribution (NYSE Group announcement of 2025-12-23, rechecked 2026-09-14); horizon now ends 2028-12-31 and 2029 dates raise explicitly.
- Evidence boundaries as complete classes (V7-005): exact-release coverage bound to an independently supplied target manifest (UNBOUND until delivered; program-wide and exact-target totals separate; type, hash and length must all match); corrections pinned to their original window and rendered CORRECTED; complete nested public shapes with read-back; coded public errors that never echo inputs; one private-store boundary for every store and CLI; shared descriptor-pinned reads for packet verify/build, observations and resolutions; challenge resolution bound to a stated criterion (allowlisted verifier or reviewer evaluation); `receipts explain` and `receipts history`; receipt categories (witness review, audit/break attempt, refusal) derived from records; one canonical public payload across CLI, static JSON, REST and MCP; Gate #15 study tooling (schema, participant packet builder, blob-bound manifest, deterministic evaluator, gate-evidence adapter).
- Source-review closure (V7-004-V4): packet equality derived only from observed bytes (empty comparison is UNVERIFIED, partial coverage INCOMPLETE); artifact reads pinned by descriptor-relative no-follow opens (an unsupported platform refuses); real challenge dispositions need a DESIGNATED appointment and a resolution needs a verification record the store executed (`yuclaw challenge verify-revision`); real reviews resolve against immutable appointment evidence (legacy reviews need a new review); typed prospective eligibility applied to the whole lineage; public boards rebuilt from a complete versioned schema (unknown/private data at any depth is refused; surfaces show UNAVAILABLE, not zero); the study kit split into a participant script and a reviewer scoring key with execution/transcript modes and an aggregate-only disclosure.
- Focused closure after source review (V7-005): `receipts export` sweeps every string through the publication policy at the shared boundary (missing denylist refuses the export; `YUCLAW_PUBLICATION_DENYLIST` names the private file for installed runs); board schema requires the state-specific keys of coverage, target and registration; Gate #15 evaluator enforces its protocol (distinct sessions, byte-bound cohorts never pooled, finite minutes, synthetic provenance, trusted-record prerequisites); ladder readiness is a full conjunction with malformed inputs never admitted; ETF proposal exemptions stay PROPOSED; A2 and Phase-C separate complete facts from registered designations and reject non-finite inputs; note-snapshot coordinator registers every connection before use and bounds queries inside PostgreSQL; README transcript header carries no date (release verification compares the block byte-for-byte); public notes composed from the recorded release policy; minimum Python 3.10 verified by compiling and running the suite on CPython 3.10.

## [6.0.1] — 2026-09-04

_Release date corrected to actual publish date (2026-09-04 10:07 UTC)._

Research & education only. Not investment advice.

### YUCLAW 6.0.1 — patch: public synchronization and CLI first-touch

patch — public synchronization and CLI first-touch; no methodology change; chain unchanged at 82.

#### Look-ahead statement — reconciled from retained records

A2 state (ii) — FACT ESTABLISHED, surfaces conflicted. From retained records only (the per-row llm_model tag on every evidence row, the local model manifest for that tag dated before the rows, the model blob's own GGUF header, the ingestion log and the worker configuration history), the only language model behind the governed in-sample rows is yuclaw-llm-70b = Meta Llama 3.1 70B Instruct, whose published pretraining cutoff is December 2023 (Meta model card); Form 4 rows come from a deterministic XML parser. The earliest in-sample date (2026-02-18) is about 26 months after that cutoff, so no filing text in the window could have been seen in training and the model's general market context also ends before the window — the README and Validation Lab wording that the cutoff "overlaps" the window was unsupported, while the methodology page's wording was correct. The supported conservative statement now stands on every surface: no parametric look-ahead from filings or market context; in-sample results remain a replay reconstruction (scoring design finalized after the window, market-layer inputs approximated, never exposed to real-time challenge) and stay disclosed as systematically optimistic and educational only. No disclosure was silently weakened: the optimism caveat is retained; only its unsupported mechanism was corrected. The registry chain records no look-ahead claim, so no registered statement is reinterpreted.

> In-sample look-ahead statement. The in-sample replay rows (signal dates 2026-02-18
> to 2026-05-13, evidence window 2026-02-18 to 2026-05-17) were built from evidence
> events extracted by one language model, Meta Llama 3.1 70B Instruct (served
> locally as yuclaw-llm-70b), whose published pretraining cutoff is December 2023
> (Meta model card). Form 4 events in the window come from a deterministic XML
> parser with no language model. The earliest in-sample date is about 26 months
> after that cutoff, so no filing text in the window could have been seen in
> training: there is no parametric look-ahead from the filings themselves, and the
> model's general market knowledge also ends before the window begins. The replay
> engine flags any as-of date before 2024-07-01 as inside the model's training
> window; no in-sample date triggers it. In-sample results nonetheless remain a
> replay reconstruction, not a live record: the scoring design was finalized in May
> 2026, after the window it is replayed over, market-layer components read
> approximated inputs, and no in-sample signal was exposed to external challenge in
> real time. In-sample results are therefore treated as systematically optimistic
> and educational only; the forward record (signal dates from 2026-05-20) is the
> look-ahead-free record.

#### Changed (copy and CLI ergonomics only)

- README and PyPI description: current-release framing (6.0.x → the GitHub Release), a first-touch command block with expected exit codes and a transcript from the release-candidate wheel, and the replication sentence derived from the public log (External-machine reproduction completed by an affiliated operator; unaffiliated replications: 0).
- Canada Resources: the evidence-tier count reads 53 = 49 Canada Resources issuers + 4 SMH-lens foreign filers (ASML, NXPI, STM, TSM), mirrored in the page's JSON.
- Today's Evidence: the two visible hashes carry distinct labels for the two distinct objects they are — "evidence-ledger root" (the Verified Research Ledger daily root) and "daily evidence block root" (the per-day public block root); no value, machine field or ledger meaning changed.
- SMH and XLK lenses: "effective evidence count" keeps its registered meaning; the line "Not the Phase-6 N_eff, which is PENDING." now sits beside it.
- Discovery: the capabilities name is "YUCLAW Evidence API" (former name recorded); the evidence index and llms.txt declare the version, the canonical base URL https://yuclaw.ca and every machine surface, all from one release manifest.
- Homepage: "Built in Canada — from Lake Ontario to Lake Louise and Kananaskis Lake — with gratitude to the country whose land and light frame this work."
- CLI: `yuclaw --help` / `-h` / `help` list every command with a one-line description (exit 0); `yuclaw check-claim --accession N` alone resolves the name from the same corpus the ticker path uses (one name → the existing passport; several → exit 2 with the candidates; none → UNSUPPORTED; malformed → exit 2); never a bare usage dump. Twelve first-touch cases are recorded against the built wheel.
- Release gates added: copy-consistency (canonical blocks byte-identical), version, base URL and endpoint inventory.

#### Unchanged

- Protocol registry: 82 chained lines, tip ac51ddfe…, byte-identical to 6.0.0. No statistic, estimator, threshold, artifact hash or ledger row changed.

#### Not in this release

- N_eff PENDING (the Phase-6 pooled-statistic N_eff — not the lens pages' effective evidence count)
- Phase-5 contribution anatomy NOT YET
- user-comprehension study NOT YET
- unaffiliated replications 0

## [6.0.0] — 2026-09-04

Research & education only. Not investment advice.

### YUCLAW 6.0.0 — Evidence-First Financial AI · The Science Trust Layer for Financial AI

Financial AI normally gives you an answer. YUCLAW gives you the evidence, what that evidence can support, what it cannot support, and whether that conclusion survived time.

#### Shipped objects — name · receipt · status

- Layered Evidence Dependency v1, first read · chain lines 81–82, sha256 0b2ac8a5967b13aa… · STRUCTURE_PRINTED — structural_completeness = PARTIAL; N_eff PENDING (the Phase-6 pooled-statistic N_eff — not the lens pages' effective evidence count); READ_SCOPE = STRUCTURAL_ONLY (chain 81–82)
- Science Trust surfaces — per-name research-state cards + machine JSON, 132 names · anchor ac51ddfe97eb… · gate GREEN (machine JSON equals the human card, byte-reproducible); staged preview, not linked from the live navigation
- Research states · sha256 0163fe63f72bb13f… · 132 names: INSUFFICIENT_EVIDENCE 132 — derived, never hand-maintained
- Discovery Ledger · sha256 4951bd6ade88722a… · 37 hypotheses in bijection with 37 registered protocol lines; status counts ACCRUING 18, INCONCLUSIVE 1, OPEN 7, REGISTERED 7, SUPERSEDED 4 — negative and inconclusive findings preserved
- Anytime Evidence Record · sha256 ac37757aa2fb8f62… · 3 prospective enrollments — ACCRUING, not adjudicated
- Evidence Completeness Profiles · sha256 3c3b4f0e6e494dfa… · 132 names; ETF class membership BLOCKED_BY_REGISTRATION
- Protocol registry · 82 chained lines, tip ac51ddfe…, chain-verified
- Public daily evidence ledger · 77 daily blocks, latest 2026-09-03 root 501adb8ec42e… · append-only, replayable
- C6 risk channel: rare-by-construction confirmed OOS (22% fire rate, n=9 held-out); sign positive at n=2 elevated — accruing · fourth read chain line 77 (98dcf74a827a…): DESCRIPTIVE
- Cross-lens reversal coherence · chain line 79 (be05bf7a9dc8…) · INSUFFICIENT — accruing, no coherence claim (chain 79)
- Consumer-posture gate · five deterministic stranger personas · GREEN (scaffold); full-form user-comprehension study NOT YET
- Replication · public log 1 entry, bundle sha256 f431f9c629ac38b5… · REPRODUCED — External-machine reproduction completed by an affiliated operator; unaffiliated replications: 0
- yuclaw 6.0.0 package · wheel + sdist sha256 attached to this release · CLI · REST · MCP · SDK

#### Not in this release

- N_eff PENDING (the Phase-6 pooled-statistic N_eff — not the lens pages' effective evidence count)
- Phase-5 contribution anatomy NOT YET
- user-comprehension study NOT YET
- unaffiliated replications 0

#### Made in Canada

Built in Canada — from Lake Ontario to Lake Louise and Kananaskis Lake — with gratitude to the country whose land and light frame this work.

## [5.3.3] — 2026-08-06

### Fixed

- **Passport status semantics**: `PARTIAL_MATCH` now requires at least
  one matched EvidenceObject (with some claim elements not matched). A
  claim that matches ZERO objects is `UNSUPPORTED` — the caption is
  unchanged: "not found in YUCLAW's corpus — never a truth verdict".
  The trigger was the empty-corpus-name case (DIA-style: a universe
  name with no evidence objects), which 5.3.2 stamped `PARTIAL_MATCH`
  with an empty `matched_evidence` array. As a side effect of the fix,
  a genuine partial match (e.g. type matched, window missed) now LISTS
  the objects that matched the matched elements instead of an empty
  array. Spec + PassportResult schema note updated; committed unit
  self-tests in `tests/test_passport_semantics.py`; the abuse matrix
  gains the empty-corpus case (32 → 33).
- **MCP offline fallback** (5.3.2's flagged same-class bug): MCP
  `get_evidence` now resolves via the bundled published-corpus snapshot
  when no research node is reachable (loud `corpus` scope block — the
  scope-block builder is shared with the CLI in
  `v3.evidence.snapshot.snapshot_corpus`, so the two surfaces cannot
  diverge). MCP `check_claim` — which already inherited the CLI's
  snapshot fallback through `passport()` — now uppercases
  `event_type`/`ticker` (case-sensitive matching made lowercase input
  silently miss) and returns the friendly public-JSON pointer instead
  of a generic "backend unavailable" when no corpus exists at all.
  MCP tools smoke-tested in the backend-less isolation suite.

### Changed

- `capabilities.json` `version` is derived from the package version at
  generation time (was hardcoded `v5.3`).
- The `why` no-backend hint gains the public-JSON pointer line
  (`https://yuclaw.ca/why/{TICKER}.json` — no backend needed).

## [5.3.2] — 2026-08-05

### Fixed

- **check-claim no-backend crash** (today's bug-class, closed): a valid
  structured or --text claim on a machine without a research node now
  resolves OFFLINE against a bundled published-corpus snapshot
  (`v3/evidence/corpus_snapshot.json.gz` — the same evidence_objects
  served at `why/{TICKER}.json`; 79 names, up to the published 100
  most-recent objects each, ~113 KB in the wheel). The passport carries
  an explicit `corpus` scope block (mode, snapshot date, per-name cap,
  live-URL confirm note); on-box passports are byte-identical to 5.3.1.
  Only when the snapshot itself is unreadable: friendly exit 3 pointing
  at the public JSON and the capabilities.json as-of recipe — never a
  traceback.
- **intake-check BOM**: CSVs are read as utf-8-sig, so Excel-exported
  files (BOM + CRLF + quoted fields) pass clean; non-UTF-8 bytes get a
  friendly refusal instead of a UnicodeDecodeError. The Excel-flavored
  fixture joins tests/fixtures.
- **Abuse-matrix gap closed**: the matrix now also feeds WELL-FORMED
  inputs under stranger conditions (run backend-less in the isolation
  suite) — a correct structured claim and a correct --text claim must
  produce a passport (offline) or the friendly research-node pointer,
  and the Excel-flavored CSV must pass intake-check clean. 28 → 32
  cases (29 hostile incl. new non-UTF-8 file + 3 well-formed).

### Changed

- CLI uppercases ticker arguments everywhere (why / verify / memo /
  check-claim; replay / events already did) and capabilities.json now
  states that JSON endpoints are case-sensitive uppercase
  (`why/NVDA.json`, not `why/nvda.json`).

## [5.3.1] — 2026-08-05

### Fixed

- **check-claim input hardening**: reversed date ranges, unknown event
  types, and bare invocations now return friendly one-liners with exit 2
  (previously a reversed range or unknown type silently produced an
  UNSUPPORTED passport — a validation error is never a corpus verdict);
  --type lists the valid taxonomy on rejection.
- **Exit-code contract** stated in help and enforced: 0 success · 1 ran
  with negative result · 2 usage/validation · 3 environment unsupported
  (verify's bad-date moved from 1 to 2).
- **Abuse matrix**: a permanent pre-release test feeds every subcommand
  the hostile input set (no/unknown args, reversed ranges, invalid dates,
  unknown types, empty/missing/garbage files) asserting zero tracebacks
  and contract-correct exits — runs in the isolation suite before every
  upload.
- **EvidenceBench items path**: format note (JSONL framing) published in
  capabilities.json, llms.txt, and the page; the index-completeness gate
  now also asserts every capabilities.json endpoint resolves.

## [5.3.0] — 2026-08-05

### Added — "Ground Truth"

- **Evidence Layer JSON API**: `why/{TICKER}.json` for all 79 names
  (anatomy + frozen EvidenceObjects + label history + the as-of
  reconstruction recipe), `capabilities.json` one-URL discovery,
  `evidence/verify.json` + per-day `ledger/{DATE}.json` for offline
  snapshot-integrity checks. Three new frozen schemas (EvidenceObject,
  WhyAnatomy, PassportResult) — eight total.
- **Evidence Passport**: `yuclaw check-claim` — deterministic claim check
  with five mechanical statuses; UNSUPPORTED means "not found in YUCLAW's
  corpus — never a truth verdict"; NOT_PARSEABLE guards against false
  denials on unstructurable text.
- **MCP v2**: get_evidence, get_signal_anatomy, check_claim,
  verify_snapshot, get_protocol — friendly no-backend behavior preserved.
- **EvidenceBench v0.1**: contamination-resistant groundedness benchmark —
  items regenerate weekly from post-cutoff evidence (generation spec
  registered, uncomputed-standard class); abstention outscores confident
  fabrication by construction; honest leaderboard opens with our own
  loudly-labeled self-evaluation row.
- **Dataset citability**: CITATION.cff, weekly dataset snapshot tags,
  release notes, "For researchers" on the replication page.

## [5.2.0] — 2026-08-05

### Added

- **`yuclaw intake-check`** — client-side pre-check of a signal CSV against
  the exact Signal Review intake rules (shared packaged module — client and
  server cannot drift). Runs entirely locally and says so; exit 0/2.
- **Five frozen v1 JSON Schemas** (SignalSnapshot, EvidenceEvent,
  ResearchProtocol, RobustnessCell, ResearchMemo) derived from live
  artifacts, served at /schemas/, checked against real outputs by a daily
  chain gate.
- **Evidence Coverage v1** (registered protocol `e3d51f5b0ca3`,
  descriptive/coverage class — explicitly not a return predictor) rendered
  on the home table and lens constituent tables with its locked caption.
- **Signal Review** product page (five-step no-upload flow, fixed founding
  tiers, EXPLORATORY (CLIENT) ceiling stated) + tier fulfillment profiles
  with a page-promise self-test; a no-form/upload/payment gate enforces the
  counsel-armed surface mechanically.
- **Universe Surface**: Explorer (client-side filter/sort over published
  data), 79 per-name Why pages (pinned template + nightly spot-walk),
  Sector overview (descriptive medians, display not inference), and the
  5-minute tour with build-captured command output.
- Nightly gate additions: schema validation, no-form, index-completeness,
  membership-drift, U350 isolation — the institutional-gates line
  continues to grow rather than shrink.

### Changed

- **License: Apache-2.0** (releases ≤5.1.x remain MIT as published);
  NOTICE ships in the wheel per Apache §4(d).
- README + comparison refresh: verify-first hero, yuclaw.ca links, honest
  v5.1 shipped-table; COMPARISON.md v1.3.

## [5.1.0] — 2026-07-31

### Added

- **The held subcommands ship**: `events` (accepted-event export, table/JSON/CSV),
  `lens` (lens summary JSON), `export` (derived-data packets), and the evidence
  memo interface (`memo --ticker/--days`, citation-verified) are now supported,
  documented surface. Backend-connected commands fail friendly without a local
  backend (message + exit 3, never a traceback — the 5.0.1 replay-lab pattern).
- **Public research panels (site)**: the SMH lens page now carries the
  four-estimand table with the conservative envelope AND a formal two-way
  cluster interval side by side, falsification battery, Form-4 transaction
  taxonomy, evidence structure/context robustness/evidence lifecycle panels,
  and the clustered decile panel on the Validation Lab — every statistic under
  a pre-registered protocol with cluster-aware inference. Headline updated to
  the completed-confirmation wording; adverse results reported as measured.
- **Evidence packets** now include the engine run artifacts
  (evidence_geometry / robustness_profile / evidence_lifecycle JSONs).

### Fixed

- Version coherence: site badge, README, User Guide, usage caveats, and the
  packaged metadata all say 5.1.0 (they disagreed across 5.0.0/5.0.1/v5.1).

## [5.0.1] — 2026-07-23

Bugs-only patch release. **No new subcommands; no scoring, methodology, or number
changes.** The pip CLI surface is identical to 5.0.0.

### Fixed

- **`replay-lab`: friendly network-error handling.** A failed bundle fetch now prints
  the URL tried, the HTTP code or reason, and the manual-download path
  (`yuclaw replay-lab /path/to/lab_replay_bundle.json`), and exits with a distinct
  code 3 (0 = reproduced, 1 = mismatch, 2 = usage, 3 = fetch failed) — no tracebacks.
- **`verify`: WARN wording.** A date/ticker with no ledger entry on this machine now
  says: "no ledger entry available on this machine — bundled demo: AMD @ 2026-05-20;
  full-record checks: yuclaw replay-lab or clone yuclaw-trust" (was a bare
  "no ledger entry", which read as a data problem on fresh installs).
- **`memo`: help text** clarifies that 5.0.x ships the earlier memo interface
  (positional ticker, `--as-of`); the evidence-memo CLI (`--ticker`/`--days`,
  citation-verified) ships in v5.1.

### Changed

- Docs only: caveats that said the `events` / `lens` / `export` / `memo` subcommands
  ship in "the next PyPI release" now say **v5.1** (5.0.1 ships without them). The
  packaged README refresh (Canada Resources links, User Guide, Forward Tracking
  naming) reaches the PyPI project page with this release.

## [4.0.1] — 2026-06-02

### Added

- **Bundled zero-backend demo.** `pip install yuclaw && yuclaw demo` now runs the full
  ~3-minute guided journey **offline** against the canonical **AMD @ 2026-05-20** signal —
  including the ledger-verification step, which recomputes the **byte-identical**
  `content_hash` (`fe7ca6df…`) committed to the public ledger. No local Postgres required.
  The demo-targeted commands (`why`, `memo`, `share`, `verify`, `cascade`) also resolve this
  one signal offline; any other ticker/date prints a clear backend-setup hint instead of an error.
  - New `v4/demo/fixtures/` (snapshot + events + ledger entry, ~10 KB) and
    `v4/demo/fixture_loader.py` (a read-only psycopg2-shaped shim).
  - Fallback triggers **only** when Postgres is unreachable — the live backend path is unchanged.

### Changed

- README: the demo is now presented as truly zero-config; the Postgres requirement is noted only
  for live signals across the full universe (`docs/v4/backend_setup.md`).

> 4.0.0 was functional but required a local backend for the demo; **4.0.1 is the recommended install.**

## [4.0.0] — 2026-06-03

v4.0 is the **Agent Research API** release. YUCLAW reads SEC filings and turns them
into *research classifications* with linked source evidence, an evidence-quality grade,
and a point-in-time hash anchored in a public git ledger — never buy/sell calls. This is
a major version: the package now installs the v3 evidence pipeline + the v4 API/CLI/SDK,
and the legacy v2.x momentum/trading stack is archived (see "Removed").

### Added

- **Unified response contract** (`v4/api/schema.py`) — a single Pydantic v2 `ResearchResponse`
  every surface returns: signal label (8-label locked vocabulary, no buy/sell), per-component
  anatomy (C1–C9 with score/confidence/rationale/evidence/`not_implemented`), composite
  confidence, evidence list, cascade, compliance block, and a `ledger_hash`. `no_data()` /
  `rate_limited()` factories; `extra="forbid"`.
- **REST API** (`v3/api/server.py`) — `/v1/signal`, `/v1/why`, `/v1/cascade`, `/v1/memo`,
  `/v1/share`, plus `/v1/verify`, `/v1/universe`, `/v1/openapi.json`, `/health`. Built on the
  shared `build_response()` builder so REST/CLI/MCP/SDK never diverge.
- **Memo Generator** — narrative research memo rendered from the locked schema (CLI `yuclaw memo`).
- **Agent-native interfaces** — MCP v2 server (`mcp.server.fastmcp.FastMCP`) plus
  LangChain (`BaseTool`) and LlamaIndex (`BaseRetriever` / `FunctionTool`) wrappers, so a signal
  is a first-class tool/retriever for AI agents.
- **`yuclaw demo`** — a ~3-minute guided "Why AMD?" journey on a real frozen signal: traced to
  its filings, point-in-time replayed, and verified against the public ledger.
- **Cascade History View** (`yuclaw cascade`) — supply/peer/cohort/etf/macro propagation across
  a hardcoded public edge graph, with decay and a de-minimis filter.
- **Share-this-Signal** (`yuclaw share`) — a self-contained, compliance-carrying HTML card.
- **API keys + metering** (`v4/auth/`) — SHA-256-hashed keys, free/anon daily tiers,
  per-request logging, `/v1/keys/info` + `/v1/keys/usage`, `429` with `retry_after`.
- **Single-source compliance** — canonical `COMPLIANCE_NOTICE` constant (version `draft-v0`);
  present on every signal response (including `401`/`429`), absent on metadata/account responses.
  Guarded by `tests/test_compliance_regression.py` (21 assertions).
- **Self-contained packaging** — `pip install yuclaw` now installs v3 + v4 + the `yuclaw_py` SDK;
  entry point `yuclaw` → `v4.cli:main`. Optional extras: `[api]`, `[mcp]`, `[agents]`.

### Changed

- `yuclaw` console entry point repointed from the v2.x trading CLI to the v4 research CLI.
- README / quickstart / DISCLAIMER reconciled to the canonical compliance wording; ~80-name
  research universe; all surfaces inherit the one `COMPLIANCE_NOTICE` constant.
- GitHub-Pages landing replaced with a minimal v4 page (`pip install yuclaw && yuclaw demo`).

### Removed

- The legacy **v2.x momentum/trading stack** (the `yuclaw/` monolith, `engines/`, `output/`,
  `data/`, `finclaw/`, `rebuild_html.py`, marketing one-pagers) is moved to `archive/v2/`
  (history preserved) and is **not** packaged or served. It used the older buy/sell vocabulary
  and on-chain anchoring framing that v4.0 deliberately moved away from.

### Verification posture

- Verification is **integrity, not merit**: a signal's content hash is committed to the public,
  git-anchored Verified Research Ledger (`yuclaw-trust`). This proves a signal existed at a given
  time and is unaltered since publication — it does **not** validate the underlying analytical claim.

## [2.3.0] — 2026-05-14

### Added

- **`yuclaw paper` command** — live Alpaca paper-trading path, distinct from
  the `yuclaw trade` campus simulation (which is untouched). Seven safety
  nets: paper-URL guard, validation ping with regenerate-keys guidance,
  `/v2/clock` market-hours check, $10k notional cap with `--force` override,
  first-run consent prompt, append-only audit log at `~/.yuclaw/orders.jsonl`,
  drawdown kill switch (HALT at −3% intraday, LIQUIDATE at −8%).
  ([`6bfe7e3`](../../commit/6bfe7e3), [`d83f102`](../../commit/d83f102))
- **`yuclaw/edge/broker_gateway.py`** — abstract broker interface, contract
  for future Robinhood/IB integrations.
- **`yuclaw/edge/alpaca_gateway.py`** — concrete REST client targeting
  `paper-api.alpaca.markets`. Hard-fails on init against live endpoints.
  Hand-rolled `requests`; no alpaca-py SDK dependency.
- **`yuclaw/edge/risk_gates.py`** — `RiskGate.check(current, baseline)`
  returns `ALLOW`/`HALT`/`LIQUIDATE` based on intraday drawdown against
  Alpaca's `account.last_equity` (auto-resets daily).
- **Live `Tok/s` and `Signal cycle` stat cards** on the dashboard via new
  `yuclaw/utils/inference_speed.py`, replacing the previously hardcoded
  "18.9 TOK/S" and "1.37ms LATENCY" strings. Measurements written to
  `output/inference_stats.json` by the nightly cron.
  ([`43c4cec`](../../commit/43c4cec))
- **`docs/methodology/backtest.md`** — transparency page covering what the
  dashboard's BACKTEST RESULTS card does and does not represent. Linked
  from dashboard footer, README, and DISCLAIMER.
  ([`eee2f84`](../../commit/eee2f84))
- **Aggregator v2.4 — 6-component per-ticker scoring**:
  `factor` 0.05 / `momentum` 0.40 / `ticker_calmar` 0.30 / `rsi_health` 0.15
  / `universe_calmar` 0.05 / `portfolio_risk` 0.05. Top STRONG_BUY tickers
  now have differentiated composites instead of tying at 0.708. Old
  implementation preserved at `yuclaw/modules/signal_aggregator_legacy.py`;
  set `YUCLAW_AGGREGATOR=legacy` to revert.
  ([`928bdae`](../../commit/928bdae))
- **Leveraged-ETF universe blocklist** (`SOXL/SOXS/TQQQ/SQQQ/UPRO/SPXU/`
  `FNGU/FNGD/BOIL/KOLD/NUGT/DUST/LABU/LABD/TNA/TZA`) so 3x/inverse products
  cannot distort momentum-weighted composites.
  ([`a013e2f`](../../commit/a013e2f))
- **Hourly oil intelligence cron** + nightly Nemotron brief split off the
  hourly fast path.
  ([`e3d40fb`](../../commit/e3d40fb), [`19bb90e`](../../commit/19bb90e))
- **Mobile-responsive dashboard CSS** — stack cards under 768px viewport
  for X traffic. Desktop ≥769px unchanged.
  ([`e30987b`](../../commit/e30987b))
- **Standalone `DISCLAIMER.md`** + disclaimer banner on every release notes
  page + repo description tightened (research only — not financial advice).
  ([`89742b1`](../../commit/89742b1), [`54c2b09`](../../commit/54c2b09))

### Changed

- **Renamed "Track Record" → "Backtest Results"** across dashboard card,
  CLI output, README, README_PACKAGE, and the one-pager (renamed from
  `institutional_onepager.md` to `onepager.md` in v2.3.0).
  Internal identifiers (`cmd_track`, `'track'` argparse dispatch,
  `output/track_record_*.json` file paths) unchanged.
  ([`f967ab5`](../../commit/f967ab5))
- **EIA oil-inventory query** now uses `facets[series][]=WCESTUS1`
  (U.S. weekly ending stocks of crude oil), where it had been picking
  the first unfiltered record (gasoline blending components imports,
  rendered as a bogus 0.1M bbl). Real inventory now reports ~452.9M.
  ([`26ab23b`](../../commit/26ab23b))
- **Nightly score regeneration cron** (`cron/nightly_score_refresh.sh`)
  now also captures pipeline runtime and Ollama inference speed via
  `yuclaw.utils.inference_speed`.
- **`health_monitor.sh` zombie alert threshold** raised from `>0` to
  `>5` to skip the benign baseline-zombie noise.
  ([`a0523a5`](../../commit/a0523a5))

### Fixed

- **48-day signal-freeze bug** in `signal_aggregator.py` — the upstream
  engines (factor_scan, backtest, risk, screener) were not in cron, so
  `aggregated_signals.json` had been showing March-23 scores dressed up
  with daily-fresh prices. The nightly refresh cron (also added) now
  regenerates scores every weekday after market close.
- **44-day oil-staleness bug** — `oil_engine.py` was not scheduled; the
  oil card on the dashboard had been rendering 2026-03-31 prices for
  six weeks. Now hourly.
  ([`e3d40fb`](../../commit/e3d40fb))
- **60-hour silent dashboard freeze** — `refresh_dashboard.sh` had been
  swallowing `git push` errors via `2>/dev/null`. After a v2.0.0 push
  from a sibling clone shifted `origin/main`, the cron's pushes were
  silently rejected as non-fast-forward and 88 commits piled up locally.
  Fixed by removing the muting and adding `git fetch + rebase --autostash`
  before push, so the cron self-heals from divergence.
  ([`bf12ef8`](../../commit/bf12ef8))
- **`health_monitor.sh` path bug** — was checking
  `~/Yuclaw/docs/data/dashboard_state.json` (capital Y, the
  rarely-updated publishable clone) instead of `~/yuclaw/...`
  (lowercase, the cron's working copy). Result: continuous STALE alerts
  against a file nothing was keeping fresh.
  ([`bf12ef8`](../../commit/bf12ef8))
- **`source ~/.yuclaw_env` env-export gap** — six cron wrappers were
  sourcing the env file without `set -a`, so `KEY=value` lines became
  shell-local and never reached Python subprocesses. Standardized to
  `{ set -a; source "$HOME/.yuclaw_env"; set +a; }` across all 7 cron
  scripts.
  ([`bf12ef8`](../../commit/bf12ef8))
- **News-sentiment parser** in `yuclaw/modules/news_sentiment.py` —
  Nemotron's reasoning content was leaking into the dashboard's
  `reason` field as raw thinking text ("We need to output JSON…").
  Parser now tries `content` then `reasoning_content`, attempts JSON
  parse on each, returns a clean "Unable to parse model response"
  fallback on failure.

### Removed

- **Hardcoded "18.9 TOK/S" and "1.37ms LATENCY"** stat cards.
  See "Added — live Tok/s and Signal cycle" above.

### Honest disclosures

- The dashboard's hardcoded `LUNR +14.68% | ASTS +10.44% | DELL +4.01%`
  row was **removed** during this release (see fix `ec444da`). The
  methodology page (`docs/methodology/backtest.md`) documents what the
  BACKTEST RESULTS panel does and does not represent.
- Real-measured Tok/s on the DGX Spark with the local LLM is **~2.2–2.7
  tok/s** on a 50-token generation, **not 18.9**. The previous marketing
  figure is now gone from the dashboard.
- **Model identity correction.** The Ollama tag `nemotron-3-super-local`
  is **Llama 3.1 70B (Q4_K_M, ~42 GB)** with a financial-analyst system
  prompt, **not** Nemotron 3 Super 120B. The actual Nemotron 3 Super 120B
  is wired in `yuclaw/core/router.py` as a dormant OpenRouter fallback
  (the real model is sm_121a-blocked on the vLLM path on this hardware,
  hence the Ollama-served Llama is the active production LLM). All
  public-facing surfaces (README, PyPI long_description, dashboard, repo
  descriptions, org bio) corrected in this release. Audit-log payloads
  schema-upgraded from `'model': 'nemotron-3-super-120B'` (string literal)
  to a structured object capturing both the Ollama tag and actual model
  metadata — see `yuclaw/memory/portfolio_memory_*.py` and
  `yuclaw/finclaw/full_pipeline.py`. Old on-chain anchors continue to
  encode the legacy literal; new anchors use the upgraded schema.

## [2.2.0] — 2026-05-12

See [v2.2.0 release notes](https://github.com/YuClawLab/yuclaw-brain/releases/tag/v2.2.0).

## [2.1.0] — 2026-05-11

See [v2.1.0 release notes](https://github.com/YuClawLab/yuclaw-brain/releases/tag/v2.1.0).

## [2.0.0] — 2026-05-10

See [v2.0.0 release notes](https://github.com/YuClawLab/yuclaw-brain/releases/tag/v2.0.0).
