"""YUCLAW v9 delta — the model-change workbench (private development layer, 2026-10-29 order).

One workflow: new company evidence → typed facts and obligations → proposed changes to a canonical three-year
cash-bridge model → counterevidence review → an approval bound to the exact baseline, sources and proposal →
a separate changes.xlsx and an independently re-computable evidence packet.

It sits beside v9.brief and reuses: v8.workbench.money (exact Decimal arithmetic), v8.workbench.ingest (SEC identity
and bounded fetch), v9.brief.contracts (record identity, decimal checks, rights classes) and the append-only,
digest-chained journal idiom of v8.workbench.store. Everything runs locally; nothing here publishes, trades or
contacts anyone. Epistemic status is explicit on every value: OBSERVED, DERIVED, ASSUMED or UNKNOWN — a missing or
unparsed amount stays UNKNOWN and is never zero.
"""
