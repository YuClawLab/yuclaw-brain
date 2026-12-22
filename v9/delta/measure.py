"""Measurement: one CostEvent per operation attempt-set. Unique operations, attempts and retries (≤2), provider and
pinned versions, external cost, human minutes, missing observations and customer-delivery work. Nothing is estimated:
an unmeasured cost or time is reported as unmeasured, never as zero, and every aggregate carries its denominator."""
from __future__ import annotations

import contextlib
import time
from decimal import Decimal

from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore, now_ts

MAX_RETRIES = 2


class Attempt:
    def __init__(self):
        self.attempts = 1; self.retries = 0; self.outcome = "FAILED"; self.cost_usd = None; self.human_minutes = None
        self.bytes_egressed = None; self.notes = None; self.customer_delivery_work = False

    def retry(self):
        if self.retries >= MAX_RETRIES:
            raise DeltaRefusal("RETRY_LIMIT", f"at most {MAX_RETRIES} retries; a repeated failure needs diagnosis, not another attempt")
        self.retries += 1; self.attempts += 1

    def committed(self, **kw):
        self.outcome = "COMMITTED"; self._set(kw)

    def refused(self, note=None):
        self.outcome = "REFUSED"; self.notes = note

    def duplicate(self):
        self.outcome = "DUPLICATE"

    def read(self):
        self.outcome = "READ"

    def _set(self, kw):
        for k, v in kw.items():
            setattr(self, k, v)


class Meter:
    def __init__(self, store: DeltaStore, task_id: str | None, *, provider: str | None = None, model_version: str | None = None, prompt_version: str | None = None, sdk_version: str | None = None):
        self.store, self.task_id = store, task_id
        self.provider, self.model_version, self.prompt_version, self.sdk_version = provider, model_version, prompt_version, sdk_version

    @contextlib.contextmanager
    def operation(self, operation: str, op_id: str, *, actor: str = "owner", provider: str | None = None, model_version: str | None = None):
        a = Attempt(); started = now_ts(); t0 = time.monotonic(); finished = None
        try:
            yield a
            finished = now_ts()
        except DeltaRefusal as exc:
            a.outcome = "ABORTED_BUDGET" if exc.code == "BUDGET_EXCEEDED" else "REFUSED"; a.notes = str(exc)[:1900]; finished = now_ts(); raise
        except Exception as exc:          # noqa: BLE001 — the failure itself is the evidence
            a.outcome = "FAILED"; a.notes = f"{type(exc).__name__}: {exc}"[:1900]; finished = now_ts(); raise
        finally:
            raw = {"cost_id": f"cost:{op_id}", "task_id": self.task_id, "operation": operation, "op_id": op_id, "attempts": a.attempts, "retries": a.retries,
                   "provider": provider or self.provider, "model_version": model_version or self.model_version, "prompt_version": self.prompt_version, "sdk_version": self.sdk_version,
                   "cost_usd": a.cost_usd, "human_minutes": a.human_minutes, "bytes_egressed": a.bytes_egressed, "outcome": a.outcome,
                   "started_at": started, "finished_at": finished, "customer_delivery_work": a.customer_delivery_work,
                   "notes": (a.notes or "") + f" elapsed_ms={int((time.monotonic() - t0) * 1000)}"}
            with contextlib.suppress(DeltaRefusal):      # a measurement failure must not mask the operation's own outcome
                self.store.put("CostEvent", raw, op_id=f"meter:{op_id}", actor=actor)


def aggregate(store: DeltaStore, task_id: str | None = None) -> dict:
    evs = [c for c in store.records("CostEvent") if task_id is None or c["task_id"] == task_id]
    ops = {}
    cost_measured = Decimal(0); cost_n = 0; mins = Decimal(0); mins_n = 0; delivery = Decimal(0); missing_finish = 0; egress = 0; egress_n = 0
    by_outcome: dict = {}
    for c in evs:
        o = ops.setdefault(c["operation"], {"unique_operations": 0, "attempts": 0, "retries": 0})
        o["unique_operations"] += 1; o["attempts"] += c["attempts"]; o["retries"] += c["retries"]
        by_outcome[c["outcome"]] = by_outcome.get(c["outcome"], 0) + 1
        if c["cost_usd"] is not None:
            cost_measured += Decimal(str(c["cost_usd"])); cost_n += 1
        if c["human_minutes"] is not None:
            mins += Decimal(str(c["human_minutes"])); mins_n += 1
            if c["customer_delivery_work"]:
                delivery += Decimal(str(c["human_minutes"]))
        if c["finished_at"] is None:
            missing_finish += 1
        if c["bytes_egressed"] is not None:
            egress += c["bytes_egressed"]; egress_n += 1
    n = len(evs)
    return {"cost_events": n, "by_operation": ops, "by_outcome": by_outcome,
            "external_cost_usd": {"sum_over_measured": format(cost_measured, "f"), "measured_n": cost_n, "unmeasured_n": n - cost_n},
            "human_minutes": {"sum_over_measured": format(mins, "f"), "measured_n": mins_n, "unmeasured_n": n - mins_n, "customer_delivery_minutes": format(delivery, "f")},
            "bytes_egressed": {"sum_over_measured": egress, "measured_n": egress_n, "unmeasured_n": n - egress_n},
            "missing_finished_at": missing_finish, "software_elapsed_is_not_human_time": True, "denominator_note": "every rate must be computed over measured_n, never over cost_events"}
