# YUCLAW 10 • Can a company make its next payment?

[Français](FR.md) · [All 47 functions](FUNCTIONS.md) · [GitHub releases](https://github.com/YuClawLab/yuclaw-brain/releases)

YUCLAW connects a cash question to the figures, dates and assumptions behind it. Use an archived passage to check a number, compare financing choices and explain what would change the result. Designed for research and education. No investment advice.

## Try a timing question

A fictional company opens the day with $4,000 available. It expects $6,000 and owes $10,000 that day. It has no credit line or grace period. All amounts are in Canadian dollars.

| Which happens first? | Cash when the payment is due | Outcome |
|---|---:|---|
| The receipt clears | $10,000 | The full payment can clear. |
| The payment falls due | $4,000 | The company is short by $6,000 at that moment. |
| The order is unknown | $4,000 or $10,000 | The bank posting times could change the answer. |

A daily total hides the difference. A useful next step is to find the posting times and check whether the funds are restricted. Even a fully covered payment says little about obligations missing from the plan.

## A research workflow

1. **Set a cutoff.** Record the company, currency and period. Separate the date of an event from the time its source became available.
2. **Trace the cash.** Link each input to a passage or table cell. Check units and restrictions, and mark assumptions explicitly.
3. **Change one condition.** Move the receipt by a day or compare a financing plan. Check dilution and which payments remain uncovered. Treat any search result as bounded by the tested range.
4. **Keep the evidence.** Save a checkpoint and compare revisions. Switch to French and review the same case. Distinguish quoted material from the conclusion in the brief.

## Scope and limits

- **Privacy.** The ordinary and private profiles differ. Check the active profile, reader and network settings. Do not rely on a local address as proof of isolation.
- **Compatibility.** The available evidence is strongest on ARM64 Linux. Two Mac PDF checks still lack results. Native Excel round trips and independent review remain open. Human comprehension has not been established.
- **Recovery.** A refused start can write a diagnostic to the workspace. Keep a pre-upgrade backup and a separate practice copy. Earlier readers cannot open the newer research history format.
- **Interpretation.** Date-only sources on the cutoff day, fractional shares and missing exchange rates require care. Check the stated assumptions. Holdings coverage can be incomplete. A saved correction history does not imply that a new challenge can be submitted in the browser.

## Install in a separate environment

Use an empty directory and the 10.0.0 wheel. Check its SHA-256 against the release manifest first. These shell commands assume Python 3.12 and may download dependencies. The workbench keeps the module name `v9.delta` for compatibility. Use fictional data only. Stop if any step fails.

```sh
python3.12 -m venv .yuclaw-10
. .yuclaw-10/bin/activate
python -m pip install ./yuclaw-10.0.0-py3-none-any.whl
python -I -m v9.delta installed --expect-wheel ./yuclaw-10.0.0-py3-none-any.whl
python -I -m v9.delta practice-init ./yuclaw-practice --question-journey --action-sources --financing --funding
python -I -m v9.delta start ./yuclaw-practice --port 0 --profile private
```

Open the local address printed in the terminal. Stop with Ctrl-C. If the protected reader or private profile cannot start, keep the protections enabled and review the diagnostic. Restore the matching earlier application and backup together if you need to go back. Retain newer edits separately.
