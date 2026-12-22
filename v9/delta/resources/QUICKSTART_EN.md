# YUCLAW model-change workbench — quickstart

## 1. What it does
New company evidence becomes proposed changes to a three-year cash-bridge model. You review the evidence and the counterevidence, approve or reject, and receive a separate `changes.xlsx` plus an evidence packet anyone can verify. Your own workbook is never modified; at most an approved change is written to a copy.

## 2. States you will see
- Fact: `PARSER_EXTRACTED` or `MODEL_EXTRACTED` (pending) → `OWNER_REVIEWED`, `OWNER_CORRECTED`, `DISPUTED` or `UNRESOLVABLE` after your review.
- Proposal: `REVIEW_REQUIRED` → `APPROVED` or `REJECTED` → `APPLIED`; `INVALIDATED` when a cited fact or source changed; `WITHDRAWN` when its drafter replaced it.
- Values: `OBSERVED`, `DERIVED`, `ASSUMED` (an explicit scenario) or `UNKNOWN` (never zero).

## 3. Reproducible example (fictional data)
```
python3 -m v9.delta selftest
python3 -m v9.delta demo --workspace /tmp/delta-demo/ws --out /tmp/delta-demo/out
python3 -m v9.delta verify /tmp/delta-demo/out/fict_expansion_packet.zip
```
The verifier reports integrity and arithmetic as PASS. Source entailment is `NOT_VERIFIED` and the reviewer label `NOT_AUTHENTICATED`, by design.

## 4. Review facts
1. Start the workbench on loopback: `python3 -m v9.delta serve --workspace <ledger> --out <dir> --port 0 --batch <BATCH.json>`
2. Open the fact-review page (`/review/facts`), choose the batch, read each passage, the proposed reading, the competing interpretation and the affected model result.
3. Choose CONFIRMED, CORRECTED (with value and error class), REJECTED (with error class) or UNRESOLVABLE. Nothing is pre-selected.
4. Command-line alternative: `python3 -m v9.delta review-fact --workspace <ledger> --fact <id> --decision CONFIRMED --reviewer <name> --role OWNER --reason "<why>"`

Only decisions recorded with the role OWNER become evaluation labels.

## 5. Export and verify
In the export view, build `changes.xlsx` and the packet, then run `python3 -m v9.delta verify <packet.zip>` on any machine with the package.

## 6. Limits
- A hash shows that bytes are unchanged; it does not show that a passage supports an interpretation.
- Figures are sensitivities of the model to typed inputs. They are not forecasts, valuations or advice.
- A funding gap is reported, never filled with assumed financing.
- The workbench is a single-user tool on loopback. A reviewer label is not an authenticated identity.
