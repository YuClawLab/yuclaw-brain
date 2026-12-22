"""R03-22 (extends the R03-21 driver: sourced financing-action amounts, their source revision, checkpoint comparison and the PORTABLE fictional legacy workbook fixture): the same-issuer connected journey through the DISPLAYED forms and controls (Chromium via Playwright), EN or FR.

One fictional issuer (ZZFX 'ZZ Fixture Co', practice seed_f15(with_question=True, whole_units=True)) on an isolated desk:
sourced question -> dated plan -> counterexample/recovery/inverse -> next-source request -> source revision -> workbook handoff/return
-> fork/package -> restart/replay. Every state change is made by filling and clicking the page's own controls.
Evidence classes are kept apart in the output:
  ui        - actions taken on displayed controls (goto/fill/select/check/click/download) and what the page then showed
  http_read - GET read-backs of JSON routes (not UI coverage)
  function  - non-UI calls in a separate interpreter: desk seeding (supported fixture builder), the library edit that stands in for
              the user's spreadsheet edit (NOT genuine Excel), placing the file in the desk inbox, and fresh-interpreter replay.
Usage: <python with playwright> -I browser_journey_r0319.py <new empty dir> <en|fr> <out.json>
       env YJ_PY = python that runs the code under test (server and helpers); YJ_PY_ARGS = extra args (e.g. -I)."""
import html as H, json, os, pathlib, re, shlex, subprocess, sys, time, traceback, urllib.parse
from playwright.sync_api import sync_playwright

root, LANG, out = pathlib.Path(sys.argv[1]), sys.argv[2], pathlib.Path(sys.argv[3]); root.mkdir(parents=True, exist_ok=False)
PY = [os.environ["YJ_PY"]] + shlex.split(os.environ.get("YJ_PY_ARGS", ""))
J = {"schema": "yuclaw.r03-22.browser-journey/1", "lang": LANG, "server_python": PY, "steps": []}
S = {}
FR = LANG == "fr"


def helper(code, *args, timeout=240):
    r = subprocess.run(PY + ["-c", code, *map(str, args)], capture_output=True, text=True, timeout=timeout, cwd=str(root))
    if r.returncode:
        raise RuntimeError(r.stderr[-1500:])
    return json.loads(r.stdout.strip().splitlines()[-1])


SEED = """import sys, json, pathlib
from v9.delta import practice as PR, desk as K, rproject as P
o = PR.init(pathlib.Path(sys.argv[1]), f15_whole_units=True); d = K.Desk(o['desk']); f = PR.seed_f15(d, o['root'], with_question=True, whole_units=True)
a = PR.seed_action_sources(d, o['root']); lw = PR.seed_legacy_workbook(d)
print(json.dumps({'root': str(o['root']), 'desk': str(o['desk']), 'project': f['project'], 'project_name': P.get(d, f['project'])['name'], 'documents': f['documents'], 'Q': f['Q'], 'A': a, 'LW': lw, 'module': K.__file__}))"""


class Srv:
    def __init__(self, tag):
        self.log = root / f"server_{tag}.log"; lf = open(self.log, "w"); ws = pathlib.Path(S["seed"]["root"])
        self.p = subprocess.Popen(["timeout", "--signal=TERM", "3000"] + PY + ["-m", "v9.delta", "serve", "--workspace", str(ws / "research/ledger"), "--desk", S["seed"]["desk"], "--out", str(ws / "out"), "--port", "0"],
                                  stdout=lf, stderr=lf, cwd=str(ws), start_new_session=True)
        for _ in range(300):
            m = re.search(r"on http://127\.0\.0\.1:(\d+)/", self.log.read_text())
            if m:
                self.base = f"http://127.0.0.1:{m.group(1)}"; return
            time.sleep(0.1)
        raise RuntimeError("server did not start: " + self.log.read_text()[-400:])

    def stop(self):
        self.p.terminate(); self.p.wait(timeout=30)


UI = []                                                             # the current step's displayed-control actions


def url(path, **p):
    return S["srv"].base + path + "?" + urllib.parse.urlencode({"lang": LANG, **p})


def go(page, path, **p):
    page.goto(url(path, **p)); UI.append(["goto", path, {k: v for k, v in p.items() if k != "lang"}]); return page


def form_of(page, action, nth=0):
    return page.locator(f'form[action*="{action}"]').nth(nth)


def fill(page, action, fields, *, button=None, nth=0, expect_status=None):
    f = form_of(page, action, nth)
    for name, val in fields.items():
        el = f.locator(f'[name="{name}"]').first; tag = el.evaluate("e => e.tagName + ':' + (e.type || '')")
        if tag.startswith("SELECT"):
            el.select_option(value=val)
        elif tag.endswith(":checkbox"):
            el.check() if val else el.uncheck()
        else:
            el.fill(val)
        UI.append(["set", action, name, val])
    btn = f.locator("button", has_text=button).first if button else f.locator("button:not([name=fp_add])").last
    label = btn.inner_text().strip()
    with page.expect_navigation():
        btn.click()
    UI.append(["click", action, label, page.url.split("?")[0].replace(S["srv"].base, "")])
    return page


def add_row(page, sec):
    with page.expect_navigation():
        page.locator(f'button[name="fp_add"][value="{sec}"]').click()
    UI.append(["click", "/project/funding", f"add row ({sec})"])


def attr(page, a, sel=None):
    loc = page.locator(sel or f"[{a}]")
    return [loc.nth(i).get_attribute(a) for i in range(loc.count())]


def q_of(page, key):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(page.url).query).get(key, [None])[0]


def http_json(ctx, path, **p):
    r = ctx.request.get(url(path, **p)); J.setdefault("http_reads", []).append([path, p, r.status])
    return json.loads(r.text())


def step(name, fn, page, ctx):
    UI.clear()
    try:
        r = fn(page, ctx); J["steps"].append({"step": name, "state": r.pop("_state", "DONE"), "ui": list(UI), **r})
    except Exception:
        J["steps"].append({"step": name, "state": "EXCEPTION", "ui": list(UI), "trace": traceback.format_exc()[-1500:], "page_url": page.url, "page_text": re.sub(r"\s+", " ", page.inner_text("body"))[:800] if page else None})
    print(J["steps"][-1]["state"], name, flush=True)


# ---------------------------------------------------------------- steps
def s1(page, ctx):
    Q = S["seed"]["Q"]; tkr, tid = Q["ticker"], Q["question"]["tid"]; out = {}
    for key in ("due", "fee"):
        fact = Q["facts"][key]
        go(page, "/thesis/context", company=tkr, tid=tid, v=1)
        with page.expect_navigation():
            page.locator("li", has_text=fact).locator("a").first.click()
        UI.append(["click", "/thesis/context", f"citation {fact}"])
        loc_shown = page.inner_text("body")
        fill(page, "/thesis/context", {"cur": "USD"})                                        # 'Preview the check'
        preview_state = attr(page, "data-check-state")
        fill(page, "/thesis/context/save", {"project": S["seed"]["project"]})
        cc = q_of(page, "cc"); out[key] = {"saved": cc, "preview_state": preview_state, "reopened": attr(page, "data-reopened"), "reopened_state": attr(page, "data-check-state"),
                                           "locator_shown": bool(re.search(r"table 0|tableau 0", loc_shown))}
        S["cc_" + key] = cc
    A_ = S["seed"]["A"]
    for key in ("draw", "drawdone", "drawcap", "mcash", "mshare", "mtotal"):                       # R03-22: question ZZFX-T2 (financing lines)
        fact = A_["facts"][key]
        go(page, "/thesis/context", company=tkr, tid=A_["question"]["tid"], v=1)
        with page.expect_navigation():
            page.locator("li", has_text=fact).locator("a").first.click()
        UI.append(["click", "/thesis/context", f"citation {fact}"])
        fill(page, "/thesis/context", {"cur": "USD"}); fill(page, "/thesis/context/save", {"project": S["seed"]["project"]})
        S["cc_" + key] = q_of(page, "cc"); out[key] = {"saved": S["cc_" + key], "reopened_state": attr(page, "data-check-state")}
    go(page, "/thesis/context", company="ZZNR", tid="ZZNR-T1", v=1)
    zznr = len(page.locator("code", has_text="fact:").all())
    go(page, "/thesis/context", company=tkr, tid=tid, v=1, fact="fact:ZZFX:not-cited (fictional)")
    uncited = attr(page, "data-abstain")
    go(page, "/thesis/context", company=tkr, tid=tid, v=1, fact=Q["facts"]["fee"])
    fill(page, "/thesis/context", {"cur": "EUR"}); wrong_cur = attr(page, "data-check-state")
    go(page, "/thesis/context", company=tkr, tid=tid, v=1, fact=Q["facts"]["fee"])
    fill(page, "/thesis/context", {"cur": "USD", "en_name": "Northern Resources (fictional)"}); wrong_ent = attr(page, "data-check-state")
    ev = http_json(ctx, "/thesis/evidence.json", company=tkr, tid=tid, v=1)
    att = {d_["citation"]["fact_id"]: [x["state"] for x in d_.get("context_check") or []] for r_ in ev.get("inputs", []) for d_ in r_.get("citations", [])}
    ok = all(out[k]["saved"] and out[k]["reopened_state"] == ["SUPPORTED"] for k in out)
    return {"_state": "DONE" if ok else "FAILED", "issuer": {"ticker": tkr, "question": f"{tid}.v1"}, "contexts": out, "negative": {"zznr_selectable_citations": zznr, "uncited_fact": uncited,
            "wrong_currency_preview": wrong_cur, "wrong_issuer_preview": wrong_ent}, "http_read_question_view": att}


BASICS = lambda label: {"fp_label": label, "fp_unit": "USD", "fp_entity": "ZZ Fixture Co", "fp_share_unit": "shares", "fp_opening_shares": "1000", "fp_asof": "2027-01-01", "fp_horizon": "2027-02-28", "fp_next_none": True,
                        "fp_pl_1_key": "ops", "fp_pl_1_amount": "40", "fp_pl_1_uses": "ANY"}


def editor_new(page):
    go(page, "/project/funding", pid=S["seed"]["project"], fpm="edit")


def save_plan(page):
    fill(page, "/project/funding", {})                                                       # Preview
    prev = attr(page, "data-claim") or attr(page, "data-claim-state")
    fill(page, "/project/funding/save", {})                                                  # Save
    return q_of(page, "plan"), prev


def plan_json(ctx, pid_, plan, rev=None):
    j = http_json(ctx, "/project/funding.json", pid=pid_, plan=plan, **({"rev": rev} if rev else {}))
    s0 = j["result"]["scenarios"][0]["outcomes"] if j["result"].get("scenarios") else {}
    return {"plan": plan, "rev": j.get("revision") or rev, "entity": j["plan"]["entity"], "money_unit": j["plan"]["money_unit"], "opening": [p_["amount"] for p_ in j["plan"]["opening"]["pools"]],
            "obligations": [{k: o.get(k) for k in ("id", "date", "amount", "origin")} | {"context": (o.get("context_ref") or {}).get("id")} for o in j["plan"]["obligations"]],
            "receipts": [{k: r_.get(k) for k in ("id", "date", "amount")} for r_ in j["plan"].get("receipts") or []],
            "paid": {x["id"]: x["paid"] for x in s0.get("obligations") or []}, "states": j["result"].get("obligation_states"), "end_cash": s0.get("end_cash"), "claim": j["result"]["claim"]["state"], "result_digest": j["result"]["result_digest"]}


def s2(page, ctx):
    pid_ = S["seed"]["project"]; editor_new(page)
    f = BASICS("PQ — question ZZFX-T1.v1 cites Payment due and Service fee (fictional)") | {"fp_ob_1_id": "DUE", "fp_ob_1_date": "2027-01-03", "fp_ob_1_amount": "30", "fp_ob_1_use": "debt", "fp_ob_1_ctx": f'{S["cc_due"]}@1', "fp_ob_1_ctxsrc": True}
    for k, v in f.items():
        el = form_of(page, "/project/funding").locator(f'[name="{k}"]').first; tag = el.evaluate("e => e.tagName + ':' + (e.type || '')")
        (el.select_option(value=v) if tag.startswith("SELECT") else (el.check() if tag.endswith(":checkbox") else el.fill(v))); UI.append(["set", "/project/funding", k, v])
    add_row(page, "ob")
    for k, v in {"fp_ob_2_id": "FEE", "fp_ob_2_date": "2027-01-03", "fp_ob_2_amount": "4", "fp_ob_2_use": "debt", "fp_ob_2_ctx": f'{S["cc_fee"]}@1', "fp_ob_2_ctxsrc": True}.items():
        el = form_of(page, "/project/funding").locator(f'[name="{k}"]').first; tag = el.evaluate("e => e.tagName + ':' + (e.type || '')")
        (el.select_option(value=v) if tag.startswith("SELECT") else (el.check() if tag.endswith(":checkbox") else el.fill(v))); UI.append(["set", "/project/funding", k, v])
    plan, _ = save_plan(page); S["pq"] = plan
    pj = plan_json(ctx, pid_, plan); S["pq_digest"] = pj["result_digest"]
    go(page, "/project/funding", pid=pid_, plan=plan, rev=1, fpm="brief")
    fill(page, "/project/funding/brief/save", {}); brief_url = page.url
    ok = pj["paid"] == {"DUE": "30", "FEE": "4"} and pj["end_cash"] == "6" and all(o["origin"] == "SOURCE" for o in pj["obligations"])
    return {"_state": "DONE" if ok else "FAILED", "plan": f"{plan}@1", "http_read": pj, "brief_saved_redirect": brief_url.replace(S["srv"].base, "")}


def s2b(page, ctx):
    """R03-21 W02: a transfer whose amount IS the cited 'Payment due', entered through the displayed transfer row and its box."""
    pid_ = S["seed"]["project"]; editor_new(page)
    f = BASICS("TQ — escrow transfer of the cited Payment due (fictional)") | {"fp_pl_1_amount": "10", "fp_ob_1_id": "DUE", "fp_ob_1_date": "2027-01-03", "fp_ob_1_amount": "30", "fp_ob_1_use": "debt", "fp_ob_1_ctx": f'{S["cc_due"]}@1', "fp_ob_1_ctxsrc": True}
    set_fields(page, f); add_row(page, "pl"); set_fields(page, {"fp_pl_2_key": "escrow", "fp_pl_2_amount": "40", "fp_pl_2_uses": "capex"})
    add_row(page, "ob"); set_fields(page, {"fp_ob_2_id": "FEE", "fp_ob_2_date": "2027-01-03", "fp_ob_2_amount": "4", "fp_ob_2_use": "debt", "fp_ob_2_ctx": f'{S["cc_fee"]}@1', "fp_ob_2_ctxsrc": True})
    box = form_of(page, "/project/funding").locator('[name="fp_tr_1_ctxsrc"]'); shown = box.count() == 1 and box.first.is_visible()
    label = box.first.evaluate("e => e.closest('label').innerText") if shown else None
    set_fields(page, {"fp_tr_1_id": "T1", "fp_tr_1_date": "2027-01-02", "fp_tr_1_amount": "30", "fp_tr_1_from": "escrow", "fp_tr_1_fuses": "capex", "fp_tr_1_to": "ops",
                      "fp_tr_1_rrule": "RELEASE", "fp_tr_1_rbasis": "HYPOTHETICAL", "fp_tr_1_nuses": "debt", "fp_tr_1_ctx": f'{S["cc_due"]}@1', "fp_tr_1_ctxsrc": True})
    fill(page, "/project/funding", {}); cited_prev = [H.unescape(x.inner_text()) for x in page.locator("[data-cited-value]").all()]
    refused = None
    fill(page, "/project/funding/save", {}); tq = q_of(page, "plan"); S["tq"] = tq
    tj = http_json(ctx, "/project/funding.json", pid=pid_, plan=tq); s0 = tj["result"]["scenarios"][0]["outcomes"]
    t1 = [a for a in tj["plan"]["actions"] if a["id"] == "T1"][0]; S["tq_digest"] = tj["result"]["result_digest"]
    go(page, "/project/funding", pid=pid_, plan=tq); cited_saved = page.locator("[data-cited]").inner_text() if page.locator("[data-cited]").count() else ""
    # a wrong amount with the box ticked is refused by the page itself
    go(page, "/project/funding", pid=pid_, plan=tq, rev=1, fpm="edit"); set_fields(page, {"fp_tr_1_amount": "31"}); fill(page, "/project/funding", {})
    refused = [x.inner_text() for x in page.locator('[role="alert"]').all()]
    obs = {"T1": t1["amount"], "T1_origin": t1["origin"], "T1_rule": t1["restriction_rule"]["kind"], "end_cash": s0["end_cash"], "escrow_end": s0["end_by_lot"].get("ZZ Fixture Co|capex"), "states": tj["result"]["obligation_states"]}
    exp = {"T1": "30", "T1_origin": "SOURCE", "T1_rule": "RELEASE", "end_cash": "16", "escrow_end": "10", "states": {"DUE": "PAID", "FEE": "PAID"}}
    ok = shown and obs == exp and any("30" in c for c in cited_prev) and ("ZZ Fixture Co" in cited_saved) and refused and any(("is not the cited value 30" in r_) or ("n'est pas la valeur citée 30" in r_) for r_ in refused)
    return {"_state": "DONE" if ok else "FAILED", "transfer_box_shown": shown, "transfer_box_label": label, "cited_in_preview": cited_prev, "cited_table_saved": cited_saved[:600], "expected": exp, "observed": obs,
            "wrong_amount_refusal": refused, "plan": f"{tq}@1"}


def s2c(page, ctx):
    """R03-22 W01: financing actions whose amounts ARE cited values, entered through the displayed action rows and their association
    selects: AQ draw 30 (occurrence evidenced, date assumed), MQ mixed settlement 12 cash + 18 shares = stated total 30 (each part
    sourced), FQ draw 30 against capacity 30. Then a wrong amount is refused on the page; a checkpoint is saved for the comparison."""
    pid_ = S["seed"]["project"]; res = {}
    editor_new(page)
    set_fields(page, BASICS("AQ — draw of the cited 30 (fictional)") | {"fp_pl_1_amount": "10", "fp_ob_1_id": "DUE35", "fp_ob_1_date": "2027-01-03", "fp_ob_1_amount": "35", "fp_ob_1_use": "debt",
               "fp_fa_1_id": "FD", "fp_fa_1_kind": "NON_REVOLVING", "fp_fa_1_capacity": "40", "fp_ac_1_id": "D1", "fp_ac_1_kind": "DRAW", "fp_ac_1_date": "2027-01-02", "fp_ac_1_amount": "30", "fp_ac_1_ref": "FD",
               "fp_ac_1_srcamt": f'{S["cc_draw"]}@1', "fp_ac_1_occref": f'{S["cc_drawdone"]}@1'})
    ctl = form_of(page, "/project/funding").locator('[name="fp_ac_1_srcamt"]'); shown = ctl.count() == 1 and ctl.first.is_visible()
    label = ctl.first.evaluate("e => e.closest('label').innerText") if shown else None
    fill(page, "/project/funding", {}); cited_prev = [H.unescape(x.inner_text()) for x in page.locator("[data-cited-value]").all()]; support = [H.unescape(x.inner_text()) for x in page.locator("[data-support]").all()]
    fill(page, "/project/funding/save", {}); aq = q_of(page, "plan"); S["aq"] = aq
    aj = http_json(ctx, "/project/funding.json", pid=pid_, plan=aq); s0 = aj["result"]["scenarios"][0]; S["aq_digest"] = aj["result"]["result_digest"]
    res["AQ"] = {"end_cash": s0["outcomes"]["end_cash"], "outstanding": s0["capacity"]["FD"]["end_outstanding"], "available": s0["capacity"]["FD"]["end_available"], "semantics": aj["plan"]["semantics"],
                 "sources": [(x["target"], x["recorded_state"]) for x in aj["plan"]["actions"][0]["amount_sources"]], "support_labels": support, "cited_in_preview": cited_prev}
    editor_new(page)
    set_fields(page, BASICS("MQ — mixed settlement, each part cited (fictional)") | {"fp_pl_1_amount": "20", "fp_in_1_id": "NM", "fp_in_1_principal": "30", "fp_in_1_cform": "PRICE", "fp_in_1_cvalue": "1", "fp_in_1_partial": "yes",
               "fp_ac_1_id": "M1", "fp_ac_1_kind": "MIXED", "fp_ac_1_date": "2027-01-02", "fp_ac_1_ref": "NM", "fp_ac_1_cash": "12", "fp_ac_1_share": "18", "fp_ac_1_total": "30", "fp_ac_1_basis": "HYPOTHETICAL_FIXED_SPLIT",
               "fp_ac_1_srccash": f'{S["cc_mcash"]}@1', "fp_ac_1_srcshare": f'{S["cc_mshare"]}@1', "fp_ac_1_srctotal": f'{S["cc_mtotal"]}@1'})
    fill(page, "/project/funding", {}); fill(page, "/project/funding/save", {}); mq = q_of(page, "plan"); S["mq"] = mq
    mj = http_json(ctx, "/project/funding.json", pid=pid_, plan=mq); s0 = mj["result"]["scenarios"][0]; S["mq_digest"] = mj["result"]["result_digest"]
    res["MQ"] = {"end_cash": s0["outcomes"]["end_cash"], "shares": mj["result"]["shares"]["issued"], "outstanding": s0["principal"]["NM"]["end_outstanding"], "basis": mj["plan"]["actions"][0]["basis"]}
    editor_new(page)
    set_fields(page, BASICS("FQ — draw of the cited 30 against capacity 30 (fictional)") | {"fp_pl_1_amount": "0", "fp_fa_1_id": "FC", "fp_fa_1_kind": "NON_REVOLVING", "fp_fa_1_capacity": "30",
               "fp_ac_1_id": "D2", "fp_ac_1_kind": "DRAW", "fp_ac_1_date": "2027-01-02", "fp_ac_1_amount": "30", "fp_ac_1_ref": "FC", "fp_ac_1_srcamt": f'{S["cc_drawcap"]}@1'})
    fill(page, "/project/funding", {}); fill(page, "/project/funding/save", {}); S["fq"] = q_of(page, "plan"); S["fq_digest"] = http_json(ctx, "/project/funding.json", pid=pid_, plan=S["fq"])["result"]["result_digest"]
    go(page, "/project/funding", pid=pid_, plan=aq, rev=1, fpm="edit"); set_fields(page, {"fp_ac_1_amount": "31"}); fill(page, "/project/funding", {})
    refused = [x.inner_text() for x in page.locator('[role="alert"]').all()]
    go(page, "/project/checkpoints", pid=pid_); fill(page, "/project/checkpoint/save", {"note": "R03-22 before the financing revision"}); S["ck1"] = q_of(page, "ck")
    exp = {"AQ": {"end_cash": "5", "outstanding": "30", "available": "10"}, "MQ": {"end_cash": "8", "shares": "18", "outstanding": "0"}}
    want_lbl = "montant sourcé ; date supposée" if FR else "amount sourced; date assumed"
    ok = shown and all(res[k][f] == v for k, d_ in exp.items() for f, v in d_.items()) and res["AQ"]["semantics"].endswith("/3") and res["MQ"]["basis"] == "HYPOTHETICAL_FIXED_SPLIT" \
        and any(want_lbl in x for x in support) and any(("is not the cited value 30" in r_) or ("n'est pas la valeur citée 30" in r_) for r_ in refused)
    return {"_state": "DONE" if ok else "FAILED", "control_shown": shown, "control_label": label, "expected": exp, "observed": res, "wrong_amount_refusal": refused, "plans": {"AQ": aq, "MQ": mq, "FQ": S["fq"]}, "checkpoint_before": S["ck1"]}


def s5b(page, ctx):
    """R03-22 W01: the financing document is revised. S0->S1b (only the mixed cash line moves) is previewed: MQ is UNRESOLVED with no
    child (no rebalancing). S0->S1 is previewed and saved: AQ draw 30->28 (end cash 5->3), MQ 12/18/30 -> 11/17/28 together (end cash
    8->9, 2 principal left and disclosed), FQ 30->32 exceeds capacity: UNRESOLVED, no child. Originals replay unchanged."""
    pid_ = S["seed"]["project"]; docs = S["seed"]["A"]["documents"]; keys = lambda p_: f"{p_}@1"
    go(page, "/project/revisions", pid=pid_); fill(page, "/project/revisions", {"doc_old": docs["zzfx_fin_s0"], "doc_new": docs["zzfx_fin_s1b"]})
    d_b = dict(zip(attr(page, "data-key"), attr(page, "data-disposition"))); body_b = page.inner_text("body")
    go(page, "/project/revisions", pid=pid_); fill(page, "/project/revisions", {"doc_old": docs["zzfx_fin_s0"], "doc_new": docs["zzfx_fin_s1"]})
    d_1 = dict(zip(attr(page, "data-key"), attr(page, "data-disposition"))); body_1 = page.inner_text("body")
    fill(page, "/project/revisions/save", {})
    children = [a.get_attribute("href") for a in page.locator("[data-child-kind] a").all()]
    plans = sorted({urllib.parse.parse_qs(urllib.parse.urlsplit(h).query).get("plan", [None])[0] for h in children if "/project/funding" in h and "fpm=brief" not in h} - {None})
    got = {}
    for p_ in plans:
        j_ = http_json(ctx, "/project/funding.json", pid=pid_, plan=p_); par = ((j_["plan"].get("derived_from") or {}).get("plan") or {}).get("id")
        for k in ("aq", "mq", "fq"):
            if par == S.get(k):
                s0 = j_["result"]["scenarios"][0]; got[k] = {"plan": p_, "end_cash": s0["outcomes"]["end_cash"], "residuals": j_["result"].get("principal_residuals")}
                if k == "aq":
                    got[k] |= {"D1": j_["plan"]["actions"][0]["gross"], "outstanding": s0["capacity"]["FD"]["end_outstanding"]}
                if k == "mq":
                    a_ = j_["plan"]["actions"][0]; got[k] |= {"cash": a_["cash_principal"], "share": a_["share_principal"], "total": a_["total_principal"], "shares": j_["result"]["shares"]["issued"]}
    S["aqn"] = (got.get("aq") or {}).get("plan"); S["mqn"] = (got.get("mq") or {}).get("plan")
    origs = {k: http_json(ctx, "/project/funding.json", pid=pid_, plan=S[k], rev=1)["result"]["result_digest"] == S[k + "_digest"] for k in ("aq", "mq", "fq")}
    exp = {"aq": {"D1": "28", "end_cash": "3", "outstanding": "28"}, "mq": {"cash": "11", "share": "17", "total": "28", "end_cash": "9", "shares": "17"}}
    ok = d_b.get(keys(S["mq"])) == "UNRESOLVED" and "fq" not in got and d_1.get(keys(S["fq"])) == "UNRESOLVED" and "CAPACITY_EXCEEDED" in body_1 and "MIXED_SPLIT_INCONSISTENT" in body_b \
        and all(got.get(k, {}).get(f) == v for k, d_ in exp.items() for f, v in d_.items()) and all(origs.values()) and any(r_.get("outstanding") == "2" for r_ in got["mq"]["residuals"] or [])
    return {"_state": "DONE" if ok else "FAILED", "s1b_dispositions": d_b, "s1_dispositions": d_1, "expected": exp, "observed": got, "originals_reproduce": origs,
            "reason_shown": {"MIXED_SPLIT_INCONSISTENT": "MIXED_SPLIT_INCONSISTENT" in body_b, "CAPACITY_EXCEEDED": "CAPACITY_EXCEEDED" in body_1}}


def set_fields(page, fields, action="/project/funding"):
    for k, v in fields.items():
        el = form_of(page, action).locator(f'[name="{k}"]').first; tag = el.evaluate("e => e.tagName + ':' + (e.type || '')")
        (el.select_option(value=v) if tag.startswith("SELECT") else (el.check() if tag.endswith(":checkbox") else el.fill(v))); UI.append(["set", action, k, v])


def s3(page, ctx):
    pid_ = S["seed"]["project"]; editor_new(page)
    set_fields(page, BASICS("CQ — counterexample: Payment due 37 (assumption against the cited 30)") | {"fp_precedence": "FEE after DUE",
               "fp_ob_1_id": "DUE", "fp_ob_1_date": "2027-01-03", "fp_ob_1_amount": "37", "fp_ob_1_use": "debt", "fp_ob_1_ctx": f'{S["cc_due"]}@1',
               "fp_rc_1_id": "R1", "fp_rc_1_date": "2027-01-02", "fp_rc_1_amount": "0", "fp_rc_1_uses": "ANY",
               "fp_op_1_id": "X2", "fp_op_1_kind": "EQUITY", "fp_op_1_date": "2027-01-02", "fp_op_1_amount": "2", "fp_op_1_price": "1", "fp_op_1_uses": "ANY"})
    add_row(page, "ob")
    set_fields(page, {"fp_ob_2_id": "FEE", "fp_ob_2_date": "2027-01-03", "fp_ob_2_amount": "4", "fp_ob_2_use": "debt", "fp_ob_2_ctx": f'{S["cc_fee"]}@1', "fp_ob_2_ctxsrc": True})
    add_row(page, "op"); set_fields(page, {"fp_op_2_id": "X5", "fp_op_2_kind": "EQUITY", "fp_op_2_date": "2027-01-02", "fp_op_2_amount": "5", "fp_op_2_price": "1", "fp_op_2_uses": "ANY"})
    cq, _ = save_plan(page); S["cq"] = cq; cj = plan_json(ctx, pid_, cq)
    # recovery (smallest tested option sets)
    go(page, "/project/funding/recovery", pid=pid_, plan=cq)
    fill(page, "/project/funding/recovery", {"fpt": "FEE"}, nth=1)
    rec_rows = list(zip([H.unescape(c.inner_text()) for c in page.locator("table tbody tr th").all()], attr(page, "data-status")))
    # inverse: capped, empty-domain and found
    inv = {}
    for tag, lo, hi, cap in (("cap1", "0", "10", "1"), ("none", "0", "0", "1"), ("found", "0", "10", "11")):
        go(page, "/project/funding/inverse", pid=pid_, plan=cq)
        fill(page, "/project/funding/inverse", {"rcpt": "R1", "fpt": "FEE", "lo": lo, "hi": hi, "cap": cap}, nth=1)
        inv[tag] = {"outcome": attr(page, "data-outcome"), "reason": attr(page, "data-reason"), "statement": [H.unescape(x.inner_text()) for x in page.locator("[data-statement]").all()],
                    "untested": attr(page, "data-untested"), "trace": list(zip([c.inner_text() for c in page.locator("table tbody tr th").all()], attr(page, "data-status")))}
    fill(page, "/project/funding/inverse/save", {}); iq = q_of(page, "plan"); S["iq"] = iq; ij = plan_json(ctx, pid_, iq)
    ok = cj["states"].get("FEE") == "SHORT_WHEN_DUE" and inv["found"]["outcome"] == ["THRESHOLD_FOUND"] and inv["cap1"]["outcome"] == ["INCOMPLETE_AT_CAP"] and inv["none"]["outcome"] == ["NO_SOLUTION"] \
        and ij["receipts"][0]["amount"] == "1" and ij["states"].get("FEE") == "PAID"
    return {"_state": "DONE" if ok else "FAILED", "counterexample_plan": f"{cq}@1", "http_read_counterexample": cj, "recovery_rows": rec_rows, "inverse": inv, "inverse_saved_plan": f"{iq}@1", "http_read_inverse_plan": ij,
            "PQ@1_unchanged": plan_json(ctx, pid_, S["pq"], 1)["result_digest"] == S["pq_digest"]}


def s4(page, ctx):
    Q = S["seed"]["Q"]
    go(page, "/thesis/context", company=Q["ticker"], tid=Q["question"]["tid"], v=1, cc=S["cc_due"])
    prefill = {n: form_of(page, "/project/request/save").locator(f'[name="{n}"]').first.input_value() for n in ("entity", "metric", "period", "question_id")}
    fill(page, "/project/request/save", {"source_class": "ISSUER_FILING", "pid": S["seed"]["project"]})
    body = page.inner_text("body")
    return {"_state": "DONE" if "Payment due" in body else "FAILED", "prefilled": prefill, "redirect": page.url.replace(S["srv"].base, ""), "project_page_lists_request": "Payment due" in body}


def s5(page, ctx):
    pid_ = S["seed"]["project"]; docs = S["seed"]["documents"]; Q = S["seed"]["Q"]
    # missing cited cell: preview only (nothing saved)
    go(page, "/project/revisions", pid=pid_)
    fill(page, "/project/revisions", {"doc_old": docs["s0"], "doc_new": docs["s1_missing"]})
    missing = {"dispositions": dict(zip(attr(page, "data-key"), attr(page, "data-disposition"))), "completeness": attr(page, "data-completeness")}
    # the real revision S0 -> S1
    go(page, "/project/revisions", pid=pid_)
    fill(page, "/project/revisions", {"doc_old": docs["s0"], "doc_new": docs["s1"]})
    pv = {"dispositions": dict(zip(attr(page, "data-key"), attr(page, "data-disposition"))), "completeness": attr(page, "data-completeness")}
    fill(page, "/project/revisions/save", {})
    children = [(a.get_attribute("href"), a.inner_text()) for a in page.locator("[data-child-kind] a").all()]
    plans = sorted({urllib.parse.parse_qs(urllib.parse.urlsplit(h).query).get("plan", [None])[0] for h, _ in children if "/project/funding" in h and "fpm=brief" not in h} - {None})
    pqn = next(p_ for p_ in plans if plan_json(ctx, pid_, p_)["obligations"][0]["amount"] in ("28", "37") and p_ != S["pq"] and plan_json(ctx, pid_, p_)["opening"] == ["40"] and plan_json(ctx, pid_, p_)["obligations"][0]["origin"] == "SOURCE")
    S["pqn"] = pqn; nj = plan_json(ctx, pid_, pqn); old = plan_json(ctx, pid_, S["pq"], 1)
    ev = http_json(ctx, "/thesis/evidence.json", company=Q["ticker"], tid=Q["question"]["tid"], v=1)
    qv = {d_["citation"]["fact_id"]: [x["state"] for x in d_.get("context_check") or []] for r_ in ev.get("inputs", []) for d_ in r_.get("citations", [])}
    exp = {"DUE": ["30", "28"], "end_cash": ["6", "8"]}; obs = {"DUE": [old["paid"]["DUE"], nj["paid"]["DUE"]], "end_cash": [old["end_cash"], nj["end_cash"]]}
    tqn = None; tx = {}
    for p_ in plans:
        j_ = http_json(ctx, "/project/funding.json", pid=pid_, plan=p_)
        if ((j_["plan"].get("derived_from") or {}).get("plan") or {}).get("id") == S.get("tq"):
            tqn = p_; t1 = [a for a in j_["plan"]["actions"] if a["id"] == "T1"][0]; s0 = j_["result"]["scenarios"][0]["outcomes"]
            tx = {"T1": t1["amount"], "rule": t1["restriction_rule"]["kind"], "basis": t1["restriction_rule"].get("basis"), "end_cash": s0["end_cash"], "escrow_end": s0["end_by_lot"].get("ZZ Fixture Co|capex"), "states": j_["result"]["obligation_states"]}
    S["tqn"] = tqn; tq_old = http_json(ctx, "/project/funding.json", pid=pid_, plan=S.get("tq"), rev=1) if S.get("tq") else {}
    tx_exp = {"T1": "28", "rule": "RELEASE", "basis": "HYPOTHETICAL", "end_cash": "18", "escrow_end": "12", "states": {"DUE": "PAID", "FEE": "PAID"}}
    ok = obs == exp and old["result_digest"] == S["pq_digest"] and missing["completeness"] == ["PARTIAL"] and tx == tx_exp and tq_old.get("result", {}).get("result_digest") == S.get("tq_digest")
    return {"_state": "DONE" if ok else "FAILED", "missing_cell_preview_only": missing, "preview": pv, "children": children, "revised_plan": pqn, "expected": exp, "observed": obs,
            "http_read_revised": nj, "original_PQ@1_reproduces": old["result_digest"] == S["pq_digest"], "question_view_after_revision": qv,
            "transfer_revised_plan": tqn, "transfer_expected": tx_exp, "transfer_observed": tx, "original_TQ@1_reproduces": tq_old.get("result", {}).get("result_digest") == S.get("tq_digest")}


LIB_EDIT = """import sys, json, io, pathlib, hashlib, shutil
from openpyxl import load_workbook
from v9.delta import research as R, desk as K, workbook_view as WV
d = K.Desk(pathlib.Path(sys.argv[1])); src = pathlib.Path(sys.argv[2]); data = src.read_bytes(); sha = hashlib.sha256(data).hexdigest()
ex = next(r for r in R.ResearchStore(d.root).current('FUNDING_EXPORT') if r['body']['sha256'] == sha)
cell = ex['body']['allowlist'][0]['cell']; sheet, addr = cell.split('!'); wb = load_workbook(io.BytesIO(data)); wb[sheet][addr] = 42
buf = io.BytesIO(); wb.save(buf); inbox = WV.folders(d)[0]; inbox.mkdir(parents=True, exist_ok=True); name = 'returned_' + sys.argv[3] + '.xlsx'; (inbox / name).write_bytes(buf.getvalue())
print(json.dumps({'export_sha256': sha, 'cell': cell, 'returned_file': name, 'returned_sha256': hashlib.sha256(buf.getvalue()).hexdigest()}))"""


def s6_real(page, ctx):
    pid_ = S["seed"]["project"]
    go(page, "/project/wbfund", pid=pid_, plan=S["pqn"])
    f = form_of(page, "/project/wbfund/export"); f.locator('input[name="ed"][value="ops"]').check(); UI.append(["set", "/project/wbfund/export", "ed", "ops"])
    with page.expect_navigation():
        f.locator("button").first.click()
    UI.append(["click", "/project/wbfund/export", "export"])
    with page.expect_download() as dl:
        page.locator('a[href*="/project/wbfund/file"]').last.click()
    UI.append(["download", "/project/wbfund/file"]); p_ = root / f"export_{LANG}.xlsx"; dl.value.save_as(p_)
    lib = helper(LIB_EDIT, S["seed"]["desk"], p_, LANG)                                       # function: library edit (NOT genuine Excel) + place in inbox
    go(page, "/project/wbfund", pid=pid_, wf=lib["returned_file"])
    wb_state = attr(page, "data-wb-state"); new_end = attr(page, "data-new-end-cash")
    fill(page, "/project/wbfund/save", {})
    child = q_of(page, "plan"); S["wb"] = child; cj = plan_json(ctx, pid_, child); src = plan_json(ctx, pid_, S["pqn"])
    ok = wb_state == ["PREVIEW"] and new_end == ["10"] and cj["opening"] == ["42"] and cj["end_cash"] == "10" and [(o["id"], o["amount"], o["origin"], o["context"]) for o in cj["obligations"]] == [(o["id"], o["amount"], o["origin"], o["context"]) for o in src["obligations"]]
    return {"_state": "DONE" if ok else "FAILED", "method": "browser download + LIBRARY edit placed in the desk inbox (not genuine Excel; Codex/owner Excel gate stays open) + browser inspect/save",
            "exported_plan": S["pqn"], "library_edit": lib, "inspect_state": wb_state, "preview_new_end_cash": new_end, "child_plan": child, "http_read_child": cj, "same_obligations_and_contexts_as_exported_plan": ok}


def s7(page, ctx):
    pid_ = S["seed"]["project"]
    go(page, "/project/checkpoints", pid=pid_)
    fill(page, "/project/checkpoint/save", {"note": "R03-22 after the financing revision"}); ck2 = q_of(page, "ck")
    go(page, "/project/checkpoints", pid=pid_); fill(page, "/project/compare", {"a": S["ck1"], "b": ck2}); cmp_txt = page.inner_text("body"); cmp_rows = page.locator("table tbody tr").count()
    S["ck_compare"] = {"a": S["ck1"], "b": ck2, "rows": cmp_rows, "shows_revised_plan": any(x in cmp_txt for x in ("AQ", "MQ")), "says_no_financial_change": ("No financial change" in cmp_txt) or ("Aucun changement financier" in cmp_txt),
                       "shows_draw_30_to_28": bool(re.search(r'D1[^\n]*gross[^\n]*"30"[^\n]*"28"', cmp_txt))}
    go(page, "/project/fork", pid=pid_)
    fill(page, "/project/fork", {"name": f"journey fork ({LANG})"})
    fill(page, "/project/fork/save", {}); fork_url = page.url.replace(S["srv"].base, "")
    go(page, "/project/package", pid=pid_)
    body = page.inner_text("body")
    with page.expect_download() as dl:
        page.locator('a[href*="download=1"]').first.click()
    UI.append(["download", "/project/package"]); pk = root / f"package_{LANG}.zip"; dl.value.save_as(pk)
    ver = helper("import sys, json, pathlib\nfrom v9.delta import ppackage as PP\nv = PP.verify3(pathlib.Path(sys.argv[1]).read_bytes())\nprint(json.dumps({'arithmetic': v['arithmetic']['state'], 'plans': (v.get('plans') or {}).get('state'), 'drafts16': (v.get('drafts16') or {}).get('state'), 'required_semantics': v.get('required_semantics')}))", pk)
    repro_shown = ("REPRODUCED" in body.upper()) or ("reproduit" in body.lower()) or ("reproduced" in body.lower())
    ok = "/project" in fork_url and ver["arithmetic"] == "REPRODUCED" and ver["plans"] == "REPRODUCED" and S["ck_compare"]["shows_revised_plan"] and not S["ck_compare"]["says_no_financial_change"] and S["ck_compare"]["shows_draw_30_to_28"]
    return {"_state": "DONE" if ok else "FAILED", "checkpoint_comparison": S["ck_compare"], "fork_redirect": fork_url, "package_page_shows_reproduced": repro_shown, "function_verify_downloaded_package": ver}


REPLAY = """import sys, json, pathlib
from v9.delta import desk as K, research as R, fplan as F
d = K.Desk(pathlib.Path(sys.argv[1])); st = R.ResearchStore(d.root); a = json.loads(sys.argv[2])
print(json.dumps({k: F.replay(d, st.get(i, r), dg)['status'] for k, (i, r, dg) in a.items()}))"""


def s8(page, ctx):
    pid_ = S["seed"]["project"]; Q = S["seed"]["Q"]
    digests = {k: (S[k], 1, plan_json(ctx, pid_, S[k], 1)["result_digest"]) for k in ("pq", "cq", "iq", "pqn", "wb", "tq", "tqn", "aq", "aqn", "mq", "mqn", "fq") if S.get(k)}
    S["srv"].stop(); S["srv"] = Srv("restart")
    seen = {}
    for k in ("pq", "pqn", "iq", "wb", "tq", "tqn", "aq", "aqn", "mqn"):
        if S.get(k):
            go(page, "/project/funding", pid=pid_, plan=S[k]); seen[k] = attr(page, "data-plan")
    go(page, "/thesis/context", company=Q["ticker"], tid=Q["question"]["tid"], v=1, cc=S["cc_due"]); seen["association"] = attr(page, "data-reopened")
    after = {k: plan_json(ctx, pid_, S[k], 1)["result_digest"] == v[2] for k, v in digests.items()}
    fresh = helper(REPLAY, S["seed"]["desk"], json.dumps({k: list(v) for k, v in digests.items()}))
    ok = all(after.values()) and all(v == "REPRODUCED" for v in fresh.values()) and all(seen.values())
    return {"_state": "DONE" if ok else "FAILED", "restarted_server_reopens": seen, "http_read_same_digests_after_restart": after, "function_fresh_interpreter_replay": fresh}


def s9_stale(page, ctx):
    """A stale inverse result: page A shows a found value; the plan gets a newer version through the editor in page B; page A's save is refused."""
    pid_ = S["seed"]["project"]; b = ctx.new_page()
    go(page, "/project/funding/inverse", pid=pid_, plan=S["cq"]); fill(page, "/project/funding/inverse", {"rcpt": "R1", "fpt": "FEE", "lo": "0", "hi": "10", "cap": "11"}, nth=1)
    go(b, "/project/funding", pid=pid_, plan=S["cq"], rev=1, fpm="edit"); set_fields(b, {"fp_pl_1_amount": "39"})
    fill(b, "/project/funding", {}); fill(b, "/project/funding/save", {}); b.close()
    resp = []
    page.on("response", lambda r: resp.append(r.status) if "/inverse/save" in r.url else None)
    form_of(page, "/project/funding/inverse/save").locator("button").first.click(); page.wait_for_load_state(); UI.append(["click", "/project/funding/inverse/save", "save (stale)"])
    flash = [x.inner_text() for x in page.locator('[role="alert"]').all()]
    return {"_state": "DONE" if resp and resp[0] == 409 else "FAILED", "save_status": resp, "flash": flash}


def s10_legacy_workbook(page, ctx):
    """R03-22 W05: the legacy template-1 copy workflow through the displayed controls on the PORTABLE fictional fixture
    (practice seed_legacy_workbook: ZZNR-T1 v2 corrects v1, 100 -> 90; the inbox workbook was made by the product's own template
    constructor). The confirmation is a FICTIONAL confirmation on this practice desk. Then an inbox link to an outside canary is
    refused on the page (no canary byte shown) and a link in the copies folder is not served. Native Excel is NOT exercised here."""
    import hashlib
    lw = S["seed"]["LW"]; desk = pathlib.Path(S["seed"]["desk"]); wb = desk / "workbooks/inbox" / lw["workbook"]; orig = hashlib.sha256(wb.read_bytes()).hexdigest()
    outside = root / "outside"; outside.mkdir(exist_ok=True); canary = b"R0322-BROWSER-CANARY"; (outside / "canary.xlsx").write_bytes(wb.read_bytes() + canary)
    go(page, "/workbook", company="ZZNR", tid="ZZNR-T1", wb=lw["workbook"])
    fill(page, "/workbook/preview", {}); pv_txt = page.inner_text("body")
    fill(page, "/workbook/confirm", {}); cf_txt = page.inner_text("body")
    created = ("Copy created" in cf_txt) or ("Copie créée" in cf_txt); unchanged = ("Your original is unchanged at" in cf_txt) or ("Votre original est inchangé" in cf_txt)
    link = page.locator('a[href*="/workbook/copy"]').first; href = link.get_attribute("href")
    with page.expect_download() as dl:
        link.click()
    UI.append(["download", "/workbook/copy", href]); blob = pathlib.Path(dl.value.path()).read_bytes()
    cell = helper("import sys, json, io\nfrom openpyxl import load_workbook\nfrom v9.delta import xlupdate as X\nd = open(sys.argv[1], 'rb').read(); ref = X.name_targets(d)['fields']['IN_PRIN_2027']; sh, c = ref.split('!')\nprint(json.dumps({'ref': ref, 'value': str(load_workbook(io.BytesIO(d))[sh][c.replace('$', '')].value)}))", dl.value.path())
    (desk / "workbooks/inbox/ZZNR_linked.xlsx").symlink_to(outside / "canary.xlsx")
    go(page, "/workbook", company="ZZNR", tid="ZZNR-T1", wb="ZZNR_linked.xlsx"); link_txt = page.inner_text("body"); link_html = page.content()
    fake = "ZZNR__yuclaw_aaaaaaaaaaaa__copy-bbbbbbbbbbbbbbbb.xlsx"; (desk / "workbooks/out" / fake).symlink_to(outside / "canary.xlsx")
    r_ = ctx.request.get(f'{S["srv"].base}/workbook/copy?company=ZZNR&tid=ZZNR-T1&f={fake}&lang={LANG}'); J.setdefault("http_reads", []).append(["/workbook/copy (link)", {}, r_.status])
    ok = created and unchanged and blob[:2] == b"PK" and cell["value"] == "90" and ("WB_INVALID" in link_txt) and canary.decode() not in link_html and canary not in r_.body() and hashlib.sha256(wb.read_bytes()).hexdigest() == orig
    return {"_state": "DONE" if ok else "FAILED", "fixture": {k: lw[k] for k in ("workbook", "changed_inputs", "expected_after_recalculation")}, "preview_shown": ("Confirm exactly this workbook copy" in pv_txt) or ("Confirmer exactement" in pv_txt),
            "copy_created": created, "original_unchanged_stated": unchanged, "download_is_xlsx": blob[:2] == b"PK", "copy_IN_PRIN_2027": cell, "link_refused": "WB_INVALID" in link_txt, "canary_absent": canary.decode() not in link_html,
            "copies_folder_link_status": r_.status, "original_sha256_unchanged": hashlib.sha256(wb.read_bytes()).hexdigest() == orig, "fictional_confirmation": True, "native_excel": "NOT_EXERCISED (Mac, Codex)"}


try:
    S["seed"] = helper(SEED, root / "ws"); J["seed"] = S["seed"]; S["srv"] = Srv("1")
    with sync_playwright() as p:
        br = p.chromium.launch(); J["browser"] = {"chromium": br.version}
        ctx = br.new_context(accept_downloads=True, locale="fr-CA" if FR else "en-CA"); page = ctx.new_page()
        for n, fn in (("1_sourced_question", s1), ("2_dated_plan", s2), ("2b_sourced_transfer", s2b), ("2c_sourced_financing_actions", s2c), ("3_counterexample_recovery_inverse", s3), ("4_next_source_request", s4), ("5_source_revision", s5), ("5b_financing_revision", s5b),
                      ("6_workbook_return", s6_real), ("7_fork_package", s7), ("8_restart_replay", s8), ("9_stale_inverse_refused", s9_stale), ("10_legacy_workbook_copy", s10_legacy_workbook)):
            step(n, fn, page, ctx)
            if J["steps"][-1]["state"] == "EXCEPTION" and n in ("1_sourced_question", "2_dated_plan"):
                break
        br.close()
finally:
    if S.get("srv"):
        try:
            S["srv"].stop()
        except Exception:
            pass
J["summary"] = {s_["step"]: s_["state"] for s_ in J["steps"]}
J["journey_state"] = "DONE" if len(J["steps"]) == 13 and all(v == "DONE" for v in J["summary"].values()) else "PARTIAL"
out.write_text(json.dumps(J, indent=1, default=str, ensure_ascii=False)); print(json.dumps(J["summary"]), J["journey_state"])
