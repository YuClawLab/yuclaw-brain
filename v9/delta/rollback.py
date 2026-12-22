"""R03-41 wa: what an older build would do with the records of this workspace (rollback operation B), from the evidence.

Two rollback operations are different things:
  A. restore an older application TOGETHER WITH the workspace snapshot taken before the upgrade (supported: the older build reads what it wrote);
  B. open a workspace that a newer build has written with an older application (unsafe whenever this check lists anything).
This check answers B for one named target build. It reads the workspace and writes nothing. A record it lists is one that the target
refuses, shows nothing for (silently ignored) or reads with a different result, as established by the R03-40 four-way table
(lead/OLDER_READERS_FOUR_WAY_R03_40.json), the R03-41 wa reads (wa/FX_DIFFERENCES_R03_41.json) and the sealed builds' own lists of the formats
they implement. Families outside that evidence are named in `scope`; an empty list is NO_KNOWN_DIFFERENCE, never a proof of equivalence.
A listed record is never removed, rewritten or relabelled to make the check pass: keep the newer workspace and use operation A instead."""
from __future__ import annotations

import os
import pathlib

from v9.delta import paycal as PC
from v9.delta.contracts import DeltaRefusal

CAL1, CAL2, CAL3 = PC.SCHEMA, PC.SCHEMA_EXACT, PC.SCHEMA_QUOTED
SPEC = tuple(f"yuclaw.thesis.spec/{n}" for n in (1, 2, 3, 4))
FPS = tuple(f"yuclaw.fplan-semantics/{n}" for n in (1, 2, 3, 4))
SCN = {"scenarios.jsonl": "yuclaw.delta.scenario/1", "scenarios_exact.jsonl": "yuclaw.delta.scenario/2", "scenarios_typed.jsonl": "yuclaw.delta.scenario/3"}
_ALL_SCN = tuple(SCN)

# What each sealed build implements (from its own sealed source at the recorded commit) and how it reads what it does implement
# (R03-40 four-way table; R03-41 wa FX reads). quotation: True when the build honours fx.convention 'from_per_to' (divides).
TARGETS = {
    "R03-21F": {"candidate": "R03-21F_526046b65045", "commit": "526046b650450e65cf26774242ba5025728b5905", "wheel_sha256": "3043330d9190d708eb8e4aaaaa037fdae91265d6b742b456c2fcefc99ad6b53d",
                "calendar": (CAL1,), "quotation": False, "spec": SPEC[:1], "scenario": _ALL_SCN[:1], "fplan": FPS[:2], "content_review": False, "link_state": False, "history_decision": False,
                "dated_evidence": None, "etf_class_rule": None, "fplan_step_range": None},
    "R03-35C": {"candidate": "R03-35C_81a44a533a8c", "commit": "81a44a533a8c6482aee41bfcfa470ac745d86cee", "wheel_sha256": "16944a39f01d73f487285bad26da0667fa1ca35bfcf66f8eed7e200e9666d892",
                "calendar": (CAL1, CAL2), "quotation": False, "spec": SPEC[:3], "scenario": _ALL_SCN[:2], "fplan": FPS, "content_review": False, "link_state": False, "history_decision": False,
                "dated_evidence": None, "etf_class_rule": False, "fplan_step_range": "INT"},
    "R03-37C": {"candidate": "R03-37C_984352650481", "commit": "9843526504811fcc52149b5ea5fae001c606f17c", "wheel_sha256": "deace0c9b1ad2a4ba6b9d1a9a3a326fe15994ea1bc675290e8dcc3df21766a93",
                "calendar": (CAL1, CAL2), "quotation": False, "spec": SPEC, "scenario": _ALL_SCN, "fplan": FPS, "content_review": True, "link_state": False, "history_decision": False,
                "dated_evidence": "PUBLISHED_ONLY", "etf_class_rule": False, "fplan_step_range": "INT"},
    "R03-38C": {"candidate": "R03-38C_26671a49bf58", "commit": "26671a49bf58c73ec7354e2aca46e1594d982eec", "wheel_sha256": "2679e811c46c06fb84501e97f4ff316cda72e7a53acfc854a7121e261df0b569",
                "calendar": (CAL1, CAL2), "quotation": True, "spec": SPEC, "scenario": _ALL_SCN, "fplan": FPS, "content_review": True, "link_state": True, "history_decision": False,
                "dated_evidence": "PUBLISHED_ONLY", "etf_class_rule": False, "fplan_step_range": "INT"},
    "R03-39C": {"candidate": "R03-39C_3d5ea69a4ada", "commit": "3d5ea69a4adaf4d8e320154b9ad1475d63ee129d", "wheel_sha256": "c9e740b4da4eb958903608026c8c76d6b04db6518ecd849c5e6ba68420c2e165",
                "calendar": (CAL1, CAL2), "quotation": True, "spec": SPEC, "scenario": _ALL_SCN, "fplan": FPS, "content_review": True, "link_state": True, "history_decision": False,
                "dated_evidence": "PUBLISHED_ONLY", "etf_class_rule": False, "fplan_step_range": "INT"},
    "R03-40C": {"candidate": "R03-40C_81a4b3cf6681", "commit": "81a4b3cf66816c0a780f597949f834b942fbc047", "wheel_sha256": "d3b0a0067dce6435aa9ca618ac62586b3d0acd7be49b9e56a95dd3eb7ca7da56",
                "calendar": (CAL1, CAL2, CAL3), "quotation": True, "spec": SPEC, "scenario": _ALL_SCN, "fplan": FPS, "content_review": True, "link_state": True, "history_decision": True,
                "dated_evidence": "PUBLISHED_ONLY", "etf_class_rule": False, "fplan_step_range": "INT", "controls_counted": True},
    # R03-42 wl: R03-41C (sealed 3dee21eb; venv bytes = wheel, evidence_r0342_*/wl/observed/VENV_IDENTITY_R03_41C.json). It has R03-40C's formats
    # and its history decision, and its /controls refuses a lost or cut-short history like this build (IR41-S1-04 / S2-01 fixed in it).
    "R03-41C": {"candidate": "R03-41C_3dee21eb05ed", "commit": "3dee21eb05eda6f07629acc822aae4d249ee3d77", "wheel_sha256": "543acb13cc39236ac3007a505ec2988f2694f01698db5aa0d4dae82c28919c97",
                "calendar": (CAL1, CAL2, CAL3), "quotation": True, "spec": SPEC, "scenario": _ALL_SCN, "fplan": FPS, "content_review": True, "link_state": True, "history_decision": True,
                "dated_evidence": "PUBLISHED_ONLY", "etf_class_rule": False, "fplan_step_range": "INT", "controls_counted": False},
    # R03-43 xc: R03-42C (sealed 4cfc2a72; venv bytes = wheel, evidence_r0343_*/xc/observed/VENV_IDENTITY_R03_42C.json). It reads every R03-42 kind
    # as this build does (dated evidence with several publications, ETF class rule, decimal range steps, /controls). Four R03-43 kinds differ
    # (observed on copies: evidence_r0343_*/xc/r0342c/ROLLBACK_B_R03_42C.json):
    #   fplan_other_plan "PAGE_REFUSED": its funding list calculates every plan of the project, so ONE plan it refuses (e.g. semantics/5) refuses the
    #       whole /project/funding page and every other plan of that project cannot be opened there (R03-43 xb lists such a plan instead).
    #   wb_explain_sheet False: it does not know the 'Dated answer' sheet R03-43 adds to a workbook export: each of its text cells is reported as an
    #       unsupported addition on every return (R0343-XW-03).
    #   wb_unit_check False: a workbook export whose question currency/scale differs from the mapped calendar item is previewed and saved as is
    #       (R0343-XW-01: this build refuses it at return).
    #   pkg_component_check False: a received project package in packages/inbox with drafts16.json removed together with its manifest entry
    #       replays SELF_CONSISTENT / REPRODUCED (R03-43 xe CH13: this build refuses it PACKAGE_COMPONENT_MISSING).
    "R03-42C": {"candidate": "R03-42C_4cfc2a728d0d", "commit": "4cfc2a728d0da0515b25e45e5d0ddad29523afa4", "wheel_sha256": "f641550f0cdbf05d9a84558a570993ddef8a8b87aefe1233810c13d93f211912",
                "calendar": (CAL1, CAL2, CAL3), "quotation": True, "spec": SPEC, "scenario": _ALL_SCN, "fplan": FPS, "content_review": True, "link_state": True, "history_decision": True,
                "dated_evidence": "PUBLICATIONS_RECORDED", "etf_class_rule": True, "fplan_step_range": "DECIMAL", "controls_counted": False,
                "fplan_other_plan": "PAGE_REFUSED", "wb_explain_sheet": False, "wb_unit_check": False, "pkg_component_check": False},
    # R03-45 za: R03-43C (sealed cb0937ea; venv bytes = wheel, evidence_r0345_*/za/observed/VENV_IDENTITY.json). It reads every R03-43 kind as
    # this build does (its own; xb lists a refused plan instead of refusing the funding page) and discloses an opening account in another
    # currency (xf1). Three R03-44 read-time corrections of a saved funding plan are absent (observed on copies: za/observed/ROLLBACK_B_*.json):
    # an undeclared transfer source (yc XR-D02), the same-day label scope (yc IR43-S6-03) and a cash settlement after the horizon (yd).
    "R03-43C": {"candidate": "R03-43C_cb0937ea80d6", "commit": "cb0937ea80d6420ed69c27d841768e1a29cbd626", "wheel_sha256": "6ab876c6e730b72c9bba16188b058b34b8ca69f528ef48f1a9f1aa1692b067e3",
                "calendar": (CAL1, CAL2, CAL3), "quotation": True, "spec": SPEC, "scenario": _ALL_SCN, "fplan": FPS, "content_review": True, "link_state": True, "history_decision": True,
                "dated_evidence": "PUBLICATIONS_RECORDED", "etf_class_rule": True, "fplan_step_range": "DECIMAL", "controls_counted": False,
                "fplan_other_plan": "LISTED", "wb_explain_sheet": True, "wb_unit_check": True, "pkg_component_check": True, "account_currency_disclosed": True, "fplan_read_time_r0344": False},
    # R03-45 za: R03-44C (sealed 85da5e77, the base of this batch; venv bytes = wheel). Every kind known on this branch is read as this build reads it
    # (observed on copies); kinds that later R03-45 work adds are NOT assessed until the harness is rerun (za/RERUN.md): see ASSESSED_TABLES.
    "R03-44C": {"candidate": "R03-44C_85da5e770cb4", "commit": "85da5e770cb479e722a9195ebae91eda0c02a949", "wheel_sha256": "2ab4169767c7a564d8c993e98c3251460547e596f4e88f0bfa6a26c064ad5747",
                "calendar": (CAL1, CAL2, CAL3), "quotation": True, "spec": SPEC, "scenario": _ALL_SCN, "fplan": FPS, "content_review": True, "link_state": True, "history_decision": True,
                "dated_evidence": "PUBLICATIONS_RECORDED", "etf_class_rule": True, "fplan_step_range": "DECIMAL", "controls_counted": False,
                "fplan_other_plan": "LISTED", "wb_explain_sheet": True, "wb_unit_check": True, "pkg_component_check": True, "account_currency_disclosed": True, "fplan_read_time_r0344": True},
}
# R03-45 za: every sealed reader observed on copies of the R03-43 and R03-44 kinds (za/observed/ROLLBACK_B_R03_45.json; venv bytes = wheels).
# R03-21F..R03-41C read the R03-43 kinds as R03-42C does (xc's four R03-42C rules were established for R03-42C only; the older builds were listed
# as "not established" and the check said NO_KNOWN_DIFFERENCE for them): the explanation sheet of a workbook export is an unsupported addition;
# a received package with drafts16 removed replays; R03-35C..R03-41C also preview a returned workbook without the currency/scale check and
# refuse the whole funding page of a project that holds a plan they refuse. R03-21F reads neither the calendar /2 such an export maps to (its
# own row) nor semantics/3-4 plans. Two more differences: before R03-42 (R0342-WD-01) a funding plan whose share step is blocked, unresolved or
# not run is shown with the engine's share count after the plan as if determined (observed R03-35C..R03-41C; R03-21F by its source, it refuses
# the semantics/4 fixture); and R03-21F, R03-35C and R03-37C report a batch completed on retry (R03-44 yf completed_on_retry) as interrupted.
for _t in ("R03-21F", "R03-35C", "R03-37C", "R03-38C", "R03-39C", "R03-40C", "R03-41C"):
    TARGETS[_t].update(wb_explain_sheet=False, pkg_component_check=False, shares_not_determined=False, batch_retry_published=_t not in ("R03-21F", "R03-35C", "R03-37C"))
    if _t != "R03-21F":
        TARGETS[_t].update(fplan_other_plan="PAGE_REFUSED", wb_unit_check=False)
for _t in ("R03-42C", "R03-43C", "R03-44C"):
    TARGETS[_t].update(shares_not_determined=True, batch_retry_published=True)
# R03-45 za addendum (expected/EXPECTED_R0345_ADDENDUM.json, written first): the plan page names what a migration did not carry over
# (R03-43 xf1/xf3/xf4: transfers, recurring items, same-day orders and 'after' links, other currencies, uncarried fields); R03-35C..R03-42C
# show the same numbers without those notes (observed); R03-21F refuses the plan's semantics.
for _t in TARGETS:
    TARGETS[_t]["migration_notes"] = _t in ("R03-43C", "R03-44C")
TARGETS["R03-43C"]["fplan_other_plan"] = TARGETS["R03-44C"]["fplan_other_plan"] = "LISTED"
# R03-52 xs (XS-OI-02 / R0352-XS-RBK-TARGETS-01): the frozen/sealed candidates after R03-44C. Identity from each one's own evidence, read-only
# (tools/r0352/establish_targets_r0352.py -> workers/xs/rollback_targets/TARGET_IDENTITY_R03_52.json): CANDIDATE.json commit and wheel sha256 =
# the wheel bytes, SHA256SUMS/PAYLOAD consistent, named as its round's candidate by the final report (R03-51C: by the external seal and its
# trusted record), and the installed reader records that wheel. Reading: observed on throwaway copies with each installed reader (the R03-45 za
# harness, groups A/B/C/F, every declared table; the R03-51 compat records; a semantics/4.1 plan: workers/xs/rollback_targets/OBSERVED_*.json,
# expectations written first). Every observed kind is read as by R03-44C, plus: plan semantics/4.1 (R03-49 wf stated reading rules) is
# implemented from R03-49C on; R03-45C and R03-48C refuse such a plan (its /4 parent stays readable).
FPS4S = FPS + ("yuclaw.fplan-semantics/4.1",)
for _t, (_cand, _commit, _wheel) in {
        "R03-45C": ("R03-45C_3ef5bacb1093", "3ef5bacb10931a554d389f71d129b4713dad971c", "3cb9747be83a23f8e9b28cc653afc68a14167badce7730c1f5025ce87f11657f"),
        "R03-48C": ("R03-48C_52b950d912fb", "52b950d912fb141e63390fa7dc981f8f084b1897", "b2cf402045b0024c5e99cdf74384e44aed23dafac326a552bc22aed19eb91e5a"),
        "R03-49C": ("R03-49C_553a3088a151", "553a3088a151a3818007f3ca3fbd96a5fa3301f2", "06059764263e95becdc3d233ab0fbad1dcceba5dfabf8bb4dba796565bdafa65"),
        "R03-50C": ("R03-50C_ae3b93abc745", "ae3b93abc74551a8bd0f790ff149c1db8888ee72", "b34b8d64ad550b317d28d5f43a2dc0f4e610e19bc815000088d077a9bf62a05a"),
        "R03-51C": ("R03-51C_bc0b96a63732", "bc0b96a637322e59f3067121825b311f5cb6b9fe", "6e4d534789fa1909f575332215c683bcb550cb0ff5bf4d820f7c23f681b586f9")}.items():
    TARGETS[_t] = dict(TARGETS["R03-44C"], candidate=_cand, commit=_commit, wheel_sha256=_wheel, fplan=FPS4S if _t in ("R03-49C", "R03-50C", "R03-51C") else FPS)
# Candidates superseded inside their round: their reading was never observed, so they are refused by name (never read as their round's build).
SUPERSEDED = {"R03-48C_195221CB2BCA": "R03-48C_52b950d912fb", "R03-48C_81B076F67FAF": "R03-48C_52b950d912fb", "R03-49C_7C9C1A84219E": "R03-49C_553a3088a151",
              "R03-49C_ABAF632CAA61": "R03-49C_553a3088a151", "R03-50C_B2B952343EE6": "R03-50C_ae3b93abc745"}


# R03-45 za (order §35 "stale compatibility evidence"): the saved-field tables (contracts.ADDITIVE_FIELDS_*) whose record kinds were observed with
# each target's installed reader on throwaway copies. A table this build declares that a target was not observed for means a kind the target may
# read differently is unassessed: with no listed record the verdict is CANNOT_DETERMINE (never NO_KNOWN_DIFFERENCE). A table is added here only
# with the harness result that observed it (za/RERUN.md); it is never added to make a check pass.
_T42 = ("ADDITIVE_FIELDS_R0342_WC",)                                             # R03-42 wl: every sealed reader (wl/ROLLBACK_B_R03_41C.json)
_T43 = ("ADDITIVE_FIELDS_R0343_XB", "ADDITIVE_FIELDS_R0343_XC", "ADDITIVE_FIELDS_R0343_XF1", "ADDITIVE_FIELDS_R0343_XF2", "ADDITIVE_FIELDS_R0343_XF3", "ADDITIVE_FIELDS_R0343_XF4")
_T44 = ("ADDITIVE_FIELDS_R0344_YE", "ADDITIVE_FIELDS_R0344_LEAD", "ADDITIVE_FIELDS_R0345_ZA")
ASSESSED_TABLES = {t: frozenset(_T42 + _T43 + _T44) for t in TARGETS}            # set from za/observed/ROLLBACK_B_*.json (all readers agree)


def unassessed_tables(target: str) -> list:
    """The ADDITIVE_FIELDS_* tables this build declares whose record kinds were not observed with `target`'s reader (sorted)."""
    from v9.delta import contracts as C
    done = ASSESSED_TABLES.get(target, frozenset())
    return sorted(n for n in dir(C) if n.startswith("ADDITIVE_FIELDS_") and n not in done)
# R03-42 wl: how each target reads three record kinds whose reading changed in R03-42 (from the sealed installed sources; observed on throwaway
# copies with every sealed reader: evidence_r0342_*/wl/ROLLBACK_B_R03_41C.json). None = the target has no reader for that record kind (not assessed here).
#   dated_evidence "PUBLISHED_ONLY": dated_evidence._rows reads source.published only (identical _rows in R03-37C..R03-41C); R03-42 saves published=null
#       with publications_recorded when one document has several recorded publication times (contracts.ADDITIVE_FIELDS_R0342_WC).
#   etf_class_rule False: etf.compare_returns (identical bytes R03-35C..R03-41C) has no SAME_LISTING_CLASS_CONFLICT rule (R03-42 WF-05).
#   fplan_step_range "INT": funding_view.derived_html reads a range search's lower bound and threshold with int() and always says step 1
#       (R0342-WE-STEP-DERIVED; the same line in R03-35C..R03-41C).
#   controls_counted True: R03-40C counts a lost or cut-short history on /controls (IR41-S1-04 / IR41-S2-01 fixed after R03-40C).
HISTORIES = ("theses/theses.jsonl", "review/research.jsonl", "scenarios/scenarios.jsonl", "changes/cards.jsonl", "notebooks/notebooks.jsonl", "review/drafts.jsonl",
             "theses/stress/requests.jsonl", "workbooks/approvals/approvals.jsonl")            # R03-41 (IR41-S2-03): the histories the history decision covers
# R03-42 wb (IR41-S4-04): journals each target has NO reader for (from the sealed installed sources; wb/observed/READER_INVENTORY.json).
# A lost journal of such a family is not "read as empty" by that target: it shows nothing from it and nothing about its loss.
NO_READER = {"R03-21F": ("scenarios/scenarios_exact.jsonl", "scenarios/scenarios_typed.jsonl", "review/content_decisions.jsonl", "protection_receipts.jsonl"),
             "R03-35C": ("scenarios/scenarios_typed.jsonl", "review/content_decisions.jsonl", "protection_receipts.jsonl")}
CONTROLS_COUNTED = ("theses/theses.jsonl", "theses/stress/requests.jsonl", "notebooks/notebooks.jsonl", "changes/cards.jsonl", "review/drafts.jsonl", "workbooks/approvals/approvals.jsonl")
SCOPE = ("HISTORY (lost or partly put-back history files)", "SCHEDULE (payment calendars: format, FX quotation and opening accounts in another currency)", "QUESTION (saved question formats)", "SCENARIO (scenario journals)",
         "FUNDING_PLAN (plan semantics)", "NOTE content-review items", "COMPANY_LINK (link state)",
         "NOTE dated evidence (a document with several recorded publication times)", "NOTE ETF return comparisons (one ticker on one exchange with two share classes)",
         "FUNDING_PLAN drafts from a range search with a step (how the search is described)",
         "R03-21F..R03-42C: FUNDING_PLAN pages of a project holding a plan the target refuses; WB_RETURN workbook exports (explanation sheet; currency/scale check); PACKAGE received project packages in packages/inbox (component check)",
         "FUNDING_PLAN read-time corrections of R03-44 (undeclared transfer source; same-day label scope; cash settlement after the horizon) and, before R03-42, share counts after a blocked share step",
         "FUNDING_PLAN migrated from a calendar: notes on what was not carried over (before R03-43)",
         "BATCH publishes completed on retry (R03-44)",
         "RESEARCH records saved in the research-record/2 format (R03-52) and the workspace start setting (START_DEFAULTS.json, R03-52)")
SCOPE_FR = ("HISTORY (fichiers d’historique perdus ou remis en partie)", "SCHEDULE (calendriers de paiements\u00a0: format, sens de cotation et comptes d’ouverture dans une autre devise)", "QUESTION (formats de question enregistrée)", "SCENARIO (journaux de scénarios)",
            "FUNDING_PLAN (sémantique des plans)", "NOTE (textes revus)", "COMPANY_LINK (état du lien)",
            "NOTE preuves datées (un document avec plusieurs heures de publication enregistrées)", "NOTE comparaisons de rendements de FNB (un symbole sur une bourse avec deux catégories de parts)",
            "FUNDING_PLAN brouillons issus d’une recherche sur un intervalle avec un pas (description de la recherche)",
            "R03-21F à R03-42C\u00a0: FUNDING_PLAN pages d’un projet qui contient un plan que la version cible refuse\u00a0; WB_RETURN classeurs exportés (feuille d’explication\u00a0; contrôle de devise et d’échelle)\u00a0; PACKAGE dossiers de projet reçus dans packages/inbox (contrôle des composants)",
            "FUNDING_PLAN corrections à la lecture de R03-44 (source de transfert non déclarée\u00a0; portée de la mention du même jour\u00a0; règlement en trésorerie après l’horizon) et, avant R03-42, nombres d’actions après une étape d’actions bloquée",
            "FUNDING_PLAN migré depuis un calendrier\u00a0: mentions de ce qui n’a pas été repris (avant R03-43)",
            "BATCH publications par lot terminées par une reprise (R03-44)",
            "RESEARCH enregistrements au format research-record/2 (R03-52) et réglage de démarrage de l’espace (START_DEFAULTS.json, R03-52)")
BASIS_TABLE = "R03-40 four-way table + R03-41 wa reads"
BASIS_SOURCE = "the target's sealed source: formats it implements"

T = {"en": {"REFUSED": "refused", "SILENTLY_IGNORED": "silently ignored (nothing shown, no warning)", "DIFFERENT_RESULT": "different result without warning", "NOT_ASSESSED": "not assessed (counted as unsafe)",
            "DATED_EVIDENCE_NO_READER": "{target} has no reader for dated-evidence notes: nothing is shown for it", "ETF_RETURNS_NO_READER": "{target} has no reader for ETF return comparisons: nothing is shown for it",
            "RESEARCH_FORMAT_NOT_READ": "{target} does not read {fmt} ({n} saved line(s) in {file}) and refuses the whole research history when it meets one, so no saved project, plan, calendar or note of this workspace can be opened there",
            "START_SETTING_NOT_READ": "this workspace asks to start with the {cur} profile ({file}); {target} has no reader for that setting and starts with its usual profile without saying so",
            "RECORD_NOT_READABLE": "this record does not have the shape this check reads ({fmt}); what {target} does with it was not assessed",
            "CAL_FORMAT_NOT_READ": "{target} does not read {fmt}: the calendar is refused", "CAL_QUOTATION_MULTIPLIED": "{target} multiplies the rate stated as item currency per calendar currency (from_per_to): {old} instead of {cur}",
            "CAL_QUOTATION_WORD_NOT_READ": "the rate is quoted with a word this build does not declare, so this build gives no answer ({cur}); {target} does not read the word and multiplies the rate: {old}",
            "CAL_ACCOUNT_CURRENCY_NOT_DISCLOSED": "account {items} is stated in another currency than the calendar; {target} counts its opening unconverted as this build does ({cur}), but shows no warning that the answer may be wrong",
            "QUESTION_FORMAT_NOT_READ": "{target} does not read {fmt}: the question is refused", "SCENARIO_FORMAT_NOT_READ": "{target} does not read {fmt} ({n} saved line(s) in {file}): those scenarios are refused as unknown",
            "FUNDING_PLAN_SEMANTICS_NOT_READ": "{target} does not implement {fmt}: the plan is refused", "CONTENT_ITEM_NO_READER": "{target} has no reader for reviewed texts: nothing is shown for it",
            "COMPANY_LINK_STATE_NOT_COMPUTED": "{target} shows the link without its state (current or stale) and gives no warning",
            "HISTORY_COUNTED_ON_CONTROLS": "{file} is missing or was put back without records that other files or an interrupted-save copy show; {target} refuses it on its pages, but its controls page and the controls file of a thesis package count it as empty or complete",
            "HISTORY_COUNTED_ON_CONTROLS_THESES": "{file} was put back without records that other files show; {target} refuses it on its pages and in thesis packages, but its controls page counts it as complete",
            "HISTORY_READ_AS_EMPTY": "{file} is missing or was put back without records that other files or an interrupted-save copy show; this build refuses it, but {target} reads it as empty or complete without warning",
            "HISTORY_NO_READER": "{file} is missing or was put back without records that other files or an interrupted-save copy show; this build refuses it, but {target} has no reader for this file: it shows nothing from it and says nothing about the loss",
            "DATED_EVIDENCE_PUBLICATIONS_NOT_READ": "the document has several recorded publication times; {target} reads only a single publication time, finds none here and shows {old} instead of {cur}",
            "ETF_CLASS_RULE_NOT_APPLIED": "the same ticker on the same exchange is declared with two share classes; {target} does not apply that rule (R03-42) and shows {old} instead of {cur}; it reports the saved comparison as a different result",
            "ETF_CLASS_RULE_NOT_APPLIED_SAVED_SAME": "the same ticker on the same exchange is declared with two share classes; {target} does not apply that rule (R03-42) and shows {old} instead of {cur}; it reports the saved comparison as reproduced",
            "FUNDING_PLAN_STEP_RANGE_FAILS": "this draft came from a range search with a step of {cur}; {target} reads the search's bounds as whole numbers and cannot show the plan page (it stops with an error)",
            "FUNDING_PLAN_STEP_SHOWN_AS_ONE": "this draft came from a range search with a step of {cur}; {target} describes the search as step {old} (amounts it never evaluated are described as evaluated)",
            "FUNDING_PAGE_REFUSED_BY_OTHER_PLAN": "another plan of this project ({fmt}) is one {target} does not read; {target} calculates every plan of the project for its funding page, so that page is refused and this plan cannot be opened there (its JSON export still opens)",
            "WB_EXPLAIN_SHEET_NOT_RECOGNISED": "this workbook export has the text sheet 'Dated answer' (R03-43); {target} does not know it and reports each of its {n} text cell(s) as an unsupported addition on every return",
            "WB_UNIT_NOT_CHECKED": "the workbook's amounts are in {cur} but the mapped calendar item is in {old}; this build refuses the return (WB_UNIT_MISMATCH), {target} previews and saves the returned number as is",
            "PACKAGE_COMPONENT_NOT_CHECKED": "this build refuses this received package ({cur}: a component it declares is missing with its manifest entry); {target} replays it as {old}",
            "FUNDING_TRANSFER_SOURCE_NOT_CHECKED": "transfer {items} moves cash from a source whose permitted uses are not stated or match no cash declared in the plan, so the calculation did not move it as stated; this build gives no confirmed answer ({cur}), {target} states {old} without saying so",
            "FUNDING_SAMEDAY_LABEL_NOT_SCOPED": "payment(s) {items} are paid in full in one tested same-day order and short in another; this build reads them as depending on the order ({cur}), {target} states {old}",
            "FUNDING_AFTER_HORIZON_NOT_DISCLOSED": "the cash settlement {items} is dated after the horizon and was not run; this build says the coverage statement is not complete funding, {target} shows the same statement ({cur}) without saying so",
            "FUNDING_SHARES_SHOWN_AS_DETERMINED": "share step(s) {items} are blocked, unresolved or not run, so this build gives no share count after the plan ({cur}); {target} shows the engine's count {old} as if it were determined",
            "FUNDING_MIGRATION_NOTES_NOT_SHOWN": "this plan was migrated from a calendar and names what was not carried over ({items}); {target} shows the plan without those notes, so the missing items are not mentioned",
            "BATCH_COMPLETED_SHOWN_INTERRUPTED": "this batch publish was stopped and then completed by a retry (checkpoint {items}); {target} still reports it as an interrupted save",
            "CANNOT_DETERMINE": "No record of an assessed family would be refused, ignored or read differently by {target}, but this build saves fields that {target}'s reading was never observed for ({tables}). This is not a successful check: whether {target} reads them the same is not known. Keep this workspace as it is; to go back to {target}, use operation A.",
            "not_opened": "Not opened and not assessed (not a regular file: a named pipe, device or socket; no YUCLAW build reads a history from it, and reading it could block): ",
            "copies": "Not assessed (files at places no YUCLAW build reads histories from, for example copies kept inside the workspace folder; keep such copies outside it): ",
            "UNSAFE": "Opening this workspace with {target} is unsafe: {n} record(s) would be refused, ignored or read differently. Keep this workspace as it is; to go back to {target}, restore it with the workspace snapshot taken before the upgrade (operation A).",
            "NO_KNOWN_DIFFERENCE": "No record of an assessed family would be refused, ignored or read differently by {target}. This is not a proof: families outside the scope below were not assessed.",
            "scope": "Assessed families: ", "a": "Operation A (supported): restore {target} with the snapshot of this workspace taken before the upgrade; newer work stays in this workspace, kept separately.",
            "nothing": "Nothing was written."},
     "fr": {"REFUSED": "refusé", "SILENTLY_IGNORED": "ignoré sans avertissement (rien n’est affiché)", "DIFFERENT_RESULT": "résultat différent sans avertissement", "NOT_ASSESSED": "non évalué (compté comme non sûr)",
            "DATED_EVIDENCE_NO_READER": "{target} n’a pas de lecteur pour les notes de preuves datées\u00a0: rien n’est affiché", "ETF_RETURNS_NO_READER": "{target} n’a pas de lecteur pour les comparaisons de rendements de FNB\u00a0: rien n’est affiché",
            "RESEARCH_FORMAT_NOT_READ": "{target} ne lit pas {fmt} ({n} ligne(s) enregistrée(s) dans {file}) et refuse tout l’historique de recherche dès qu’il en rencontre une\u00a0: aucun projet, plan, calendrier ni aucune note enregistrés dans cet espace ne peut y être ouvert",
            "START_SETTING_NOT_READ": "cet espace demande à démarrer avec le profil {cur} ({file})\u00a0; {target} ne lit pas ce réglage et démarre avec son profil habituel sans le signaler",
            "RECORD_NOT_READABLE": "cet enregistrement n’a pas la forme que ce contrôle lit ({fmt})\u00a0; ce que {target} en fait n’a pas été évalué",
            "CAL_FORMAT_NOT_READ": "{target} ne lit pas {fmt} : le calendrier est refusé", "CAL_QUOTATION_MULTIPLIED": "{target} multiplie le taux indiqué en devise de l’élément par devise du calendrier (from_per_to) : {old} au lieu de {cur}",
            "CAL_QUOTATION_WORD_NOT_READ": "le taux est coté avec un mot que cette version ne déclare pas, donc cette version ne donne aucune réponse ({cur}) ; {target} ne lit pas ce mot et multiplie le taux : {old}",
            "CAL_ACCOUNT_CURRENCY_NOT_DISCLOSED": "le compte {items} est exprimé dans une autre devise que le calendrier\u00a0; {target} compte son solde d’ouverture sans conversion comme cette version ({cur}), mais n’avertit pas que la réponse peut être fausse",
            "QUESTION_FORMAT_NOT_READ": "{target} ne lit pas {fmt} : la question est refusée", "SCENARIO_FORMAT_NOT_READ": "{target} ne lit pas {fmt} ({n} ligne(s) enregistrée(s) dans {file}) : ces scénarios sont refusés comme inconnus",
            "FUNDING_PLAN_SEMANTICS_NOT_READ": "{target} n’applique pas {fmt} : le plan est refusé", "CONTENT_ITEM_NO_READER": "{target} n’a pas de lecteur pour les textes revus : rien n’est affiché",
            "COMPANY_LINK_STATE_NOT_COMPUTED": "{target} affiche le lien sans son état (actuel ou périmé) et ne donne aucun avertissement",
            "HISTORY_COUNTED_ON_CONTROLS": "{file} est absent ou a été remis sans des enregistrements que d’autres fichiers ou une copie d’enregistrement interrompu montrent\u00a0; {target} le refuse sur ses pages, mais sa page de contrôles et le fichier de contrôles d’un dossier de question le comptent comme vide ou complet",
            "HISTORY_COUNTED_ON_CONTROLS_THESES": "{file} a été remis sans des enregistrements que d’autres fichiers montrent\u00a0; {target} le refuse sur ses pages et dans les dossiers de question, mais sa page de contrôles le compte comme complet",
            "HISTORY_READ_AS_EMPTY": "{file} est absent ou a été remis sans des enregistrements que d’autres fichiers ou une copie d’enregistrement interrompu montrent\u00a0; cette version le refuse, mais {target} le lit comme vide ou complet sans avertissement",
            "HISTORY_NO_READER": "{file} est absent ou a été remis sans des enregistrements que d’autres fichiers ou une copie d’enregistrement interrompu montrent\u00a0; cette version le refuse, mais {target} n’a pas de lecteur pour ce fichier\u00a0: elle n’en affiche rien et ne signale pas la perte",
            "DATED_EVIDENCE_PUBLICATIONS_NOT_READ": "le document a plusieurs heures de publication enregistrées\u00a0; {target} ne lit qu’une seule heure de publication, n’en trouve aucune ici et affiche {old} au lieu de {cur}",
            "ETF_CLASS_RULE_NOT_APPLIED": "le même symbole sur la même bourse est déclaré avec deux catégories de parts\u00a0; {target} n’applique pas cette règle (R03-42) et affiche {old} au lieu de {cur}\u00a0; elle signale la comparaison enregistrée comme un résultat différent",
            "ETF_CLASS_RULE_NOT_APPLIED_SAVED_SAME": "le même symbole sur la même bourse est déclaré avec deux catégories de parts\u00a0; {target} n’applique pas cette règle (R03-42) et affiche {old} au lieu de {cur}\u00a0; elle signale la comparaison enregistrée comme reproduite",
            "FUNDING_PLAN_STEP_RANGE_FAILS": "ce brouillon vient d’une recherche sur un intervalle avec un pas de {cur}\u00a0; {target} lit les bornes de la recherche comme des nombres entiers et ne peut pas afficher la page du plan (elle s’arrête sur une erreur)",
            "FUNDING_PLAN_STEP_SHOWN_AS_ONE": "ce brouillon vient d’une recherche sur un intervalle avec un pas de {cur}\u00a0; {target} décrit la recherche avec un pas de {old} (des montants jamais évalués sont présentés comme évalués)",
            "FUNDING_PAGE_REFUSED_BY_OTHER_PLAN": "un autre plan de ce projet ({fmt}) n’est pas lu par {target}\u00a0; {target} calcule tous les plans du projet pour sa page de financement, donc cette page est refusée et ce plan ne peut pas y être ouvert (son export JSON s’ouvre encore)",
            "WB_EXPLAIN_SHEET_NOT_RECOGNISED": "cet export de classeur contient la feuille de texte «\u00a0Réponse datée\u00a0» (R03-43)\u00a0; {target} ne la connaît pas et signale chacune de ses {n}\u00a0cellule(s) de texte comme un ajout non pris en charge à chaque retour",
            "WB_UNIT_NOT_CHECKED": "les montants du classeur sont en {cur} mais l’élément de calendrier associé est en {old}\u00a0; cette version refuse le retour (WB_UNIT_MISMATCH), {target} le prévisualise et enregistre le nombre retourné tel quel",
            "PACKAGE_COMPONENT_NOT_CHECKED": "cette version refuse ce dossier reçu ({cur}\u00a0: un composant qu’il déclare manque avec son entrée de manifeste)\u00a0; {target} le rejoue comme {old}",
            "FUNDING_TRANSFER_SOURCE_NOT_CHECKED": "le transfert {items} déplace de la trésorerie depuis une source dont les usages permis ne sont pas indiqués ou ne correspondent à aucune trésorerie déclarée dans le plan, donc le calcul ne l’a pas déplacée comme indiqué\u00a0; cette version ne donne aucune réponse confirmée ({cur}), {target} affirme {old} sans le signaler",
            "FUNDING_SAMEDAY_LABEL_NOT_SCOPED": "le ou les paiements {items} sont payés en totalité dans un ordre testé le même jour et insuffisants dans un autre\u00a0; cette version les lit comme dépendant de l’ordre ({cur}), {target} affirme {old}",
            "FUNDING_AFTER_HORIZON_NOT_DISCLOSED": "le règlement en trésorerie {items} est daté après l’horizon et n’a pas été calculé\u00a0; cette version indique que l’énoncé de couverture n’est pas un financement complet, {target} affiche le même énoncé ({cur}) sans le signaler",
            "FUNDING_SHARES_SHOWN_AS_DETERMINED": "la ou les étapes d’actions {items} sont bloquées, non résolues ou non calculées, donc cette version ne donne aucun nombre d’actions après le plan ({cur})\u00a0; {target} affiche le nombre du moteur {old} comme s’il était déterminé",
            "FUNDING_MIGRATION_NOTES_NOT_SHOWN": "ce plan a été migré depuis un calendrier et nomme ce qui n’a pas été repris ({items})\u00a0; {target} affiche le plan sans ces mentions, donc les éléments manquants ne sont pas signalés",
            "BATCH_COMPLETED_SHOWN_INTERRUPTED": "cette publication par lot a été interrompue puis terminée par une reprise (point de contrôle {items})\u00a0; {target} la signale encore comme un enregistrement interrompu",
            "CANNOT_DETERMINE": "Aucun enregistrement d’une famille évaluée ne serait refusé, ignoré ou lu autrement par {target}, mais cette version enregistre des champs dont la lecture par {target} n’a jamais été observée ({tables}). Ce n’est pas une vérification réussie\u00a0: on ne sait pas si {target} les lit de la même façon. Gardez cet espace tel quel\u00a0; pour revenir à {target}, utilisez l’opération A.",
            "not_opened": "Non ouverts et non évalués (ce n’est pas un fichier ordinaire\u00a0: tube nommé, périphérique ou socket\u00a0; aucune version de YUCLAW n’y lit d’historique, et le lire pourrait bloquer)\u00a0: ",
            "copies": "Non évalués (fichiers à des emplacements où aucune version de YUCLAW ne lit d’historique, par exemple des copies gardées dans le dossier de l’espace de travail\u00a0; gardez ces copies hors de ce dossier)\u00a0: ",
            "UNSAFE": "Ouvrir cet espace de travail avec {target} n’est pas sûr : {n} enregistrement(s) seraient refusés, ignorés ou lus autrement. Gardez cet espace tel quel ; pour revenir à {target}, restaurez-la avec la copie de l’espace prise avant la mise à niveau (opération A).",
            "NO_KNOWN_DIFFERENCE": "Aucun enregistrement d’une famille évaluée ne serait refusé, ignoré ou lu autrement par {target}. Ce n’est pas une preuve : les familles hors du périmètre ci-dessous n’ont pas été évaluées.",
            "scope": "Familles évaluées\u00a0: ", "a": "Opération A (prise en charge) : restaurez {target} avec la copie de cet espace prise avant la mise à niveau ; le travail plus récent reste dans cet espace, conservé à part.",
            "nothing": "Rien n’a été écrit."}}


def _desk_root(workspace) -> pathlib.Path:
    p = pathlib.Path(workspace).expanduser()
    for cand in (p / "desk", p):
        if (cand / "DESK.json").is_file():
            return cand
    raise DeltaRefusal("ROLLBACK_WORKSPACE", f"{p.name or p} is not a readable YUCLAW workspace (no desk/DESK.json); nothing was checked")


def locations() -> tuple:
    """R03-42 wb (IR41-S4-02): the fixed places, relative to the desk folder, where every assessed build reads a saved history (history_restart.REL,
    the three scenario journals spelt out). No sealed build reads a journal anywhere else (no recursive search; wb/observed/READER_INVENTORY.json)."""
    from v9.delta import history_presence as HP, history_restart as HR
    out = []
    for r in HR.REL:
        out += [f"scenarios/{n}" for n in HP.SCENARIO_JOURNALS] if r == "scenarios/scenarios*.jsonl" else [r]
    return tuple(out)


def _located(rel: str) -> bool:
    """A journal at a product location: decided by its place in the workspace, never by a folder or file name looking like a backup."""
    from v9.delta import workspace as w
    p = pathlib.PurePosixPath(rel)
    return rel in locations() or (str(p.parent) == "scenarios" and bool(w._JOURNAL_NAME.fullmatch(p.name)))     # a later build's scenario journal


def _discovered(root) -> set:
    from v9.delta import history_presence as HP
    root = pathlib.Path(root); out = set()
    for p in root.rglob("*"):
        try:
            if not p.is_file():
                continue
        except OSError:
            continue
        m = HP._Q.match(p.name)
        if m and m.group("name").endswith(".jsonl"):
            out.add((p.parent / m.group("name")).relative_to(root).as_posix())
        elif p.name.endswith(".jsonl"):
            out.add(p.relative_to(root).as_posix())
    return out


def journals(root) -> list[str]:
    """IR41-S3-02 / R03-42 wb: the journals whose history this build checks: every journal the product keeps (whether present or not) and every
    journal found (or named by an interrupted-save copy) at a product location. A *.jsonl elsewhere is not a history any build reads: see copies()."""
    return sorted(set(locations()) | {j for j in _discovered(root) if _located(j)})


def copies(root) -> list[str]:
    """R03-42 wb (IR41-S4-02): *.jsonl files (or interrupted-save copies of one) found in the workspace OUTSIDE the product's journal locations, e.g.
    a backup folder kept inside the desk. No assessed build reads them; they are listed as not assessed and never decide the verdict."""
    return sorted(j for j in _discovered(root) if not _located(j))


BASIS_XC = "R03-43 xc: observed with R03-21F, R03-35C and R03-37C on copies (evidence_r0343_*/xc/observed): they never read fx.convention and multiply"


def _unknown_quotation_words(b: dict) -> list:
    """R03-43 xc (WA-D6): cross-currency items whose fx.convention is present but is neither declared word. This build refuses such a calendar
    (no answer); R03-21F, R03-35C and R03-37C do not read the word and multiply the rate."""
    ccy = b.get("currency")
    return [i.get("id") for i in b.get("items") or [] if isinstance(i, dict) and (i.get("currency") or ccy) != ccy and isinstance(i.get("fx"), dict)
            and "convention" in i["fx"] and i["fx"].get("convention") not in PC.FX_CONVENTIONS]


def _word_readings(cal: dict) -> tuple:
    """(this build's reading, the reading of a build that multiplies every rate) for a calendar with an unknown quotation word."""
    import copy
    def pick(c):
        try:
            r = PC.run(c)
        except DeltaRefusal as exc:
            return exc.code
        return f'{r["status"]} {r["worst"]["slack"]}'
    old = copy.deepcopy(cal); ccy = old.get("currency")
    for i in old.get("items") or []:
        if isinstance(i, dict) and (i.get("currency") or ccy) != ccy and isinstance(i.get("fx"), dict):
            i["fx"] = dict(i["fx"], convention=PC.FX_CONVENTIONS[0])
    return pick(cal), pick(old)


def _reading(r):
    if r is None:
        return None
    if r.get("refused"):
        return r["refused"]
    return f'{r["status"]} {r["slack"]}'


BASIS_WL = "the target's sealed source; observed on copies with every sealed reader (R03-42 wl)"


def _lang_num(v, lang):
    """A reading written for the reader: state codes stay codes (stable); words and a decimal comma follow the language."""
    fr = lang == "fr"; num = lambda x: x.replace(".", ",") if fr else x          # noqa: E731
    if isinstance(v, dict) and "all_documents" in v:                          # dated evidence: the two views
        return ((f'{v["at_cutoff"]} à la date limite, ' if fr else f'{v["at_cutoff"]} at the cutoff, ') if v.get("at_cutoff") else "") + (f'{v["all_documents"]} sur tous les documents' if fr else f'{v["all_documents"]} over all documents')
    if isinstance(v, dict) and "state" in v:                                  # a return comparison
        return v["state"] + (f' ({", ".join(v["incompatible"])})' if v.get("incompatible") else "") + ((f', écart {num(v["difference_pp"])}' if fr else f', difference {v["difference_pp"]}') if v.get("difference_pp") is not None else "")
    if isinstance(v, str) and " " in v:                                      # R03-43 xc: "HOLDS 6.82" / "FAILS -0.005": the code stays, the number follows the language
        code, _, n = v.partition(" ")
        if n.lstrip("-").replace(".", "", 1).isdigit():
            return f"{code} {num(n)}"
    return num(v) if isinstance(v, str) and v.replace(".", "", 1).isdigit() else v


def _de_view(res: dict) -> dict:
    f = lambda v: None if v is None else (v.get("outcome") or v.get("state"))      # noqa: E731
    return {"at_cutoff": f(res.get("at_cutoff")), "all_documents": f(res["all_documents"])}


def _de_meaning(res: dict):
    return [None if v is None else (v.get("outcome") or v.get("state"), v.get("event_date"), [s_["use"] for s_ in v["statements"]], {k: x["state"] for k, x in (v.get("dimensions") or {}).items()})
            for v in (res.get("at_cutoff"), res["all_documents"])]


def _dated_evidence(root, r, b, row):
    """R03-42 wl: a dated-evidence record citing a document with several recorded publication times (R03-42 wc saves published=null and
    publications_recorded). A target that reads only `published` evaluates the same record with no publication time: the same evaluation
    as this build's on the record without the additive field (dated_evidence._rows is otherwise identical). Listed only when the two differ."""
    from v9.delta import dated_evidence as DE, desk as K, events_view as EV
    if not any(len([x for x in ((s_.get("source") or {}).get("publications_recorded") or []) if x]) > 1 for s_ in b.get("statements") or []):
        return
    try:
        states = EV.recheck(K.Desk(root), b)                                    # the reopened page rechecks the quotations, as both builds do
        cur = DE.evaluate(b, states)
        old_b = dict(b, statements=[dict(s_, source={k: v for k, v in (s_.get("source") or {}).items() if k != "publications_recorded"}) for s_ in b["statements"]])
        old = DE.evaluate(old_b, states)
    except (DeltaRefusal, KeyError, TypeError, ValueError):
        return                                                                 # not readable as dated evidence by this build either: nothing to compare
    if _de_meaning(cur) != _de_meaning(old):
        row(r, "DIFFERENT_RESULT", "DATED_EVIDENCE_PUBLICATIONS_NOT_READ", BASIS_WL, b.get("schema"), current=_de_view(cur), target=_de_view(old))


def _etf_returns(r, b, row):
    """R03-42 wl: a saved ETF return comparison recomputed without the same-listing share-class rule (R03-42 WF-05), as a target without
    it does on reopening. Listed when the two recomputations differ; which of the two reopen messages the target shows depends on what was saved."""
    from v9.delta import etf as EF
    try:
        cur, old = EF.compare_returns(b["a"], b["b"]), EF.compare_returns(b["a"], b["b"], class_conflict_rule=False)
    except (DeltaRefusal, KeyError, TypeError, ValueError, ArithmeticError):
        return
    if cur["result_digest"] != old["result_digest"]:
        f = lambda x: {"state": x["state"], "incompatible": list(x["incompatible"]), "difference_pp": x.get("difference_pp")}     # noqa: E731
        same = old["result_digest"] == (b.get("result") or {}).get("result_digest")
        row(r, "DIFFERENT_RESULT", "ETF_CLASS_RULE_NOT_APPLIED_SAVED_SAME" if same else "ETF_CLASS_RULE_NOT_APPLIED", BASIS_WL, b.get("schema"), current=f(cur), target=f(old))


def _step_range(r, b, row):
    """R03-42 wl (R0342-WE-STEP-DERIVED): a plan draft saved from a range search with a step. The target's funding page computes
    int(threshold) > int(lower) when both are present (it raises on a decimal) and always describes the range as step 1."""
    d = b.get("derived_from") or {}; dom = d.get("domain") or {}
    if not d.get("inverse") or d.get("recovery_witness") or dom.get("kind") != "STEP":
        return
    lo, thr, step = dom.get("lower"), d.get("threshold"), str(dom.get("step"))
    try:
        if thr is not None and lo is not None:
            int(thr) > int(lo)                                                 # noqa: B015 - the target's own expression
    except (TypeError, ValueError):
        row(r, "REFUSED", "FUNDING_PLAN_STEP_RANGE_FAILS", BASIS_WL, None, current=step, target=None); return
    if step != "1":
        row(r, "DIFFERENT_RESULT", "FUNDING_PLAN_STEP_SHOWN_AS_ONE", BASIS_WL, None, current=step, target="1")


BASIS_XF1 = ("R03-43 xf1: the same answer observed with R03-42C, R03-40C, R03-39C, R03-38C, R03-37C, R03-35C and R03-21F (payment-calendar/1) on a fictional "
             "calendar (evidence_r0343_*/xf1/observed/oldreaders_account_currency.txt); R03-41C lies between builds that agree and was not run")
BASIS_XC42 = "R03-43 xc: the R03-42C sealed source; observed on copies with the installed R03-42C reader (evidence_r0343_*/xc/r0342c)"
EXPLAIN_SHEETS = ("Dated answer", "Réponse datée")                              # wb_return.EXPLAIN_SHEET (R0343-XW-03)


def _wb_export(root, st, r, b, row, tg, basis=BASIS_XC42):
    """R03-43 xc: a workbook export record as R03-42C reads it at return (explanation sheet; currency/scale of the mapped calendar item)."""
    from v9.delta import wb_return as WR
    base = b.get("baseline") or {}
    if tg.get("wb_explain_sheet") is False and any(s_ in EXPLAIN_SHEETS for s_ in base.get("sheets") or []):
        n = _explain_cells(root, b)
        row(r, "DIFFERENT_RESULT", "WB_EXPLAIN_SHEET_NOT_RECOGNISED", basis, b.get("schema"), lines=n)
    if tg.get("wb_unit_check") is False:
        meta = base.get("meta") or {}; sc = b.get("schedule") or {}
        try:
            cal = st.get(sc.get("id"), sc.get("rev"))["body"]
        except Exception:                                                       # noqa: BLE001 — the calendar's own absence is listed elsewhere
            return
        bad = WR.unit_mismatch(meta.get("CURRENCY"), meta.get("UNIT"), cal, b.get("mapping") or {})
        if bad:
            items = {i.get("id"): i for i in cal.get("items") or []}; m0 = next(iter((b.get("mapping") or {}).values()), {})
            it = items.get(m0.get("item")) or {}
            row(r, "DIFFERENT_RESULT", "WB_UNIT_NOT_CHECKED", basis, b.get("schema"), current=f'{meta.get("CURRENCY")} ({meta.get("UNIT")})',
                target=f'{it.get("currency") or cal.get("currency")} ({cal.get("unit")})', problems=bad)


def _explain_cells(root, b) -> int | None:
    """How many text cells the explanation sheet holds in the exported file (None when the file is not in this workspace)."""
    try:
        import io as _io
        from openpyxl import load_workbook
        p = pathlib.Path(root) / "workbooks" / "exports" / pathlib.Path(b["file"]).name      # wb_return._dir (no Desk object: nothing is created)
        if _special(p):                                                         # R03-43 xf3 (IR43-S3-09): never opened
            return None
        from v9.delta import isolation as _ISO                                  # R03-48 wp: read by the protected reader
        wb = _ISO.load_workbook(_read(p))
        return sum(1 for s_ in EXPLAIN_SHEETS if s_ in wb.sheetnames for i, row_ in enumerate(wb[s_].iter_rows(values_only=True), 1)        # R03-42C's _diff skips A1
                   for j, v in enumerate(row_, 1) if v is not None and (i, j) != (1, 1))
    except Exception:                                                           # noqa: BLE001
        return None


BASIS_ZA = "R03-45 za: observed on throwaway copies with the installed sealed readers, wheel bytes verified (evidence_r0345_*/za/observed)"


def _fplan_read_time(r, b, row, tg=None):
    """R03-45 za: the three read-time corrections R03-44 makes to a saved funding plan (the engine result, claim and digests are unchanged; a
    build before R03-44 shows the recorded reading). Allow-list: a row only when this build's own reading of the plan names one of them.
      transfer_sources (yc XR-D02): a transfer whose source uses are not stated or match no declared cash -> no confirmed answer here;
      read_states / SAMEDAY_LABEL_SCOPE (yc IR43-S6-03): a day paid in full in one tested order and short in another -> ORDER_DEPENDENT here;
      after_horizon_settlements (yd YD-FPLAN-HZ-01): a cash settlement after the horizon -> 'not complete funding' here."""
    import copy
    from v9.delta import fcontrol as FC, fplan as FP
    try:
        body = FP.plan_body(r)
        res = FP.run(copy.deepcopy(body))
    except DeltaRefusal:
        return                                                                  # refused alike (or listed by another rule)
    ctl = FC.controlling(res, body); codes = {c.get("code") for c in ctl.get("controls") or []}
    if (tg or {}).get("shares_not_determined") is False and ctl.get("shares_not_determined"):   # R0342-WD-01: not before R03-42
        row(r, "DIFFERENT_RESULT", "FUNDING_SHARES_SHOWN_AS_DETERMINED", BASIS_ZA, None, items=sorted({x.get("action") for x in ctl["shares_not_determined"]} - {None}),
            current="NOT_DETERMINED", target=(res.get("shares") or {}).get("after"))
    if (tg or {}).get("fplan_read_time_r0344"):
        return
    rec_claim = (res.get("claim") or {}).get("state"); read_claim = FC.read_claim(res, ctl).get("state")
    rec_states = res.get("obligation_states") or {}; read_states = FC.read_states(res)
    moved = sorted(k for k in read_states if read_states.get(k) != rec_states.get(k))
    if "SAMEDAY_LABEL_SCOPE" in codes or moved:
        old = "FAILED_OBLIGATION" if "SAMEDAY_LABEL_SCOPE" in codes else (ctl.get("classification_recorded_basis") or ctl.get("classification"))
        row(r, "DIFFERENT_RESULT", "FUNDING_SAMEDAY_LABEL_NOT_SCOPED", BASIS_ZA, None, items=moved, current=ctl.get("classification"),
            target=f'{old} ({", ".join(sorted({str(rec_states.get(k)) for k in moved})) or "DAY_SHORTFALL_PRIORITY_UNKNOWN"})')
    xs = FC.transfer_sources(res, body)
    if xs:
        before = ctl.get("classification_recorded_basis") or ("FAILED_OBLIGATION" if "SAMEDAY_LABEL_SCOPE" in codes else ctl.get("classification"))
        changed = read_claim != rec_claim or before != ctl.get("classification")
        row(r, "DIFFERENT_RESULT" if changed else "SILENTLY_IGNORED", "FUNDING_TRANSFER_SOURCE_NOT_CHECKED", BASIS_ZA, None, items=[x["id"] for x in xs],
            current=f'{ctl.get("classification")} / {read_claim}', target=f'{before} / {rec_claim}')
    ah = FP.after_horizon_settlements(body, res)
    if ah:
        row(r, "SILENTLY_IGNORED", "FUNDING_AFTER_HORIZON_NOT_DISCLOSED", BASIS_ZA, None, items=[a["item"] for a in ah], current=read_claim, target=rec_claim)


def _inbox_packages(root, rows, basis=BASIS_XC42):
    """R03-43 xc: a received project package this build refuses for a missing declared component (PACKAGE_COMPONENT_MISSING) replays in R03-42C."""
    from v9.delta import ppackage as PP
    inbox = pathlib.Path(root) / "packages" / "inbox"
    for p in sorted(inbox.glob("*.zip")) if inbox.is_dir() else []:
        if p.is_symlink() or not p.is_file():
            continue
        try:
            v = PP.verify3(_read(p))
        except Exception:                                                       # noqa: BLE001 — any other refusal is the same in both builds
            continue
        if (v.get("integrity") or {}).get("state") == "REFUSED" and (v.get("integrity") or {}).get("code") == "PACKAGE_COMPONENT_MISSING":
            rel = str(p.relative_to(root))
            rows.append({"kind": "PACKAGE", "id": None, "revision": None, "name": rel, "format": None, "outcome": "DIFFERENT_RESULT", "why": "PACKAGE_COMPONENT_NOT_CHECKED",
                         "basis": basis, "detail": {"file": rel, "current": "PACKAGE_COMPONENT_MISSING", "target": "SELF_CONSISTENT / REPRODUCED"}})


def _from_venv(raw: str, venv) -> tuple:
    """R03-52 xs: identify the older build from the environment it is installed in (its files only; nothing there is run). Many builds
    report the version 9.1.0, so a name typed by the user is not evidence of which reader is installed: the environment's recorded wheel
    digest is compared with the sealed wheels whose reading was observed, and every installed product file with its record."""
    from v9.delta import build_identity as BI
    idn = BI.of_venv(venv); folder = pathlib.Path(str(venv)).name
    if idn.get("state") != "FOUND":
        raise DeltaRefusal("ROLLBACK_TARGET_IDENTITY", f"no single yuclaw installation was found in the environment {folder} ({idn.get('state')}); nothing was checked")
    if not idn.get("wheel_sha256"):
        raise DeltaRefusal("ROLLBACK_TARGET_IDENTITY", f"the environment {folder} does not record which wheel was installed (version {idn.get('version')}); nothing was checked")
    if (idn.get("files") or {}).get("match") != "MATCHES_RECORD":
        raise DeltaRefusal("ROLLBACK_TARGET_IDENTITY", f"the installed files in {folder} differ from their package record ({(idn.get('files') or {}).get('match')}); nothing was checked")
    name = next((k for k, t in TARGETS.items() if t["wheel_sha256"] == idn["wheel_sha256"]), None)
    kb = (idn.get("known_build") or {}).get("candidate")
    if name is None:
        what = f"{kb} (version {idn.get('version')})" if kb else f"a {idn.get('version')} build this program does not list (wheel {idn['wheel_sha256'][:12]}…)"
        if kb and kb.upper() in SUPERSEDED:                                      # R03-52 xs
            what += f", superseded inside its round by {SUPERSEDED[kb.upper()]}"
        raise DeltaRefusal("ROLLBACK_TARGET", f"the environment {folder} holds {what}; how that build reads saved records is not established (known: {', '.join(TARGETS)}); nothing was checked")
    if raw:
        named = raw.upper().partition("_")[0]
        if named != name or ("_" in raw and raw.upper() != TARGETS[name]["candidate"].upper()):
            raise DeltaRefusal("ROLLBACK_TARGET_IDENTITY", f"{raw} was named, but the environment {folder} holds {TARGETS[name]['candidate']}; nothing was checked")
    return name, "INSTALLED_ENVIRONMENT"


def resolve_target(target, target_wheel=None, target_venv=None) -> tuple:
    """R03-45 za (order §35): (build name, how its identity was checked). The target is named by its build ("R03-43C") or its sealed candidate
    id ("R03-43C_cb0937ea80d6"); a known build with another candidate suffix, or a wheel file whose sha256 is not the sealed wheel's, is
    ROLLBACK_TARGET_IDENTITY (nothing checked): the reading was observed for those bytes only. An unknown or missing name is ROLLBACK_TARGET."""
    raw = str(target or "").strip()
    if target_venv not in (None, ""):
        name, how = _from_venv(raw, target_venv)
        if target_wheel in (None, ""):
            return name, how
        raw = TARGETS[name]["candidate"]                                         # both given: the wheel file must be that build's wheel too
    if not raw:
        raise DeltaRefusal("ROLLBACK_TARGET", "no target build was named (--target); nothing was checked")
    name, _, suffix = raw.upper().partition("_")
    tg = TARGETS.get(name)
    if tg is None:
        raise DeltaRefusal("ROLLBACK_TARGET", f"{raw} is not a build whose reading of saved records is established (known: {', '.join(TARGETS)}); nothing was checked")
    how = "NAME_ONLY"
    if suffix:
        if raw.upper() != tg["candidate"].upper():
            if raw.upper() in SUPERSEDED:                                        # R03-52 xs: named, with the reason
                raise DeltaRefusal("ROLLBACK_TARGET_IDENTITY", f"{raw} was superseded inside its round by {SUPERSEDED[raw.upper()]}; its reading of saved records was never observed; nothing was checked")
            raise DeltaRefusal("ROLLBACK_TARGET_IDENTITY", f"{raw} is not the sealed candidate whose reading was observed for {name} ({tg['candidate']}); nothing was checked")
        how = "CANDIDATE_ID"
    if target_wheel not in (None, ""):
        import hashlib
        p = pathlib.Path(str(target_wheel)).expanduser()
        try:
            got = hashlib.sha256(_read(p)).hexdigest()
        except OSError as exc:
            raise DeltaRefusal("ROLLBACK_TARGET_IDENTITY", f"the target wheel {p.name} cannot be read ({type(exc).__name__}); nothing was checked") from None
        if got != tg["wheel_sha256"]:
            raise DeltaRefusal("ROLLBACK_TARGET_IDENTITY", f"the wheel {p.name} has sha256 {got[:12]}…, not the sealed {name} wheel {tg['wheel_sha256'][:12]}… whose reading was observed; nothing was checked")
        how = "WHEEL_SHA256"
    return name, how


def check(workspace, target: str, target_wheel=None, target_venv=None) -> dict:
    """Rows for every record of this workspace that `target` cannot read with the same meaning. Reads only; writes nothing."""
    name, how = resolve_target(target, target_wheel, target_venv); tg = TARGETS[name]
    root = _desk_root(workspace); rows = []
    from v9.delta import research as R
    st = R.ResearchStore(root)
    from v9.delta import history_presence as HP
    hist = []; seen = set()                                                     # R03-41 (IR41-S2-03): a lost or partly put-back history is refused by
    found = _discovered(root); js = sorted(set(locations()) | {j for j in found if _located(j)}); other = sorted(j for j in found if not _located(j))
    for j in js:                                                                 # R03-43 xf5 (IR43-S5-01): xf3's check restored: each history location
        if _special(root / j):                                                   # stat THROUGH the path (also inside a linked desk folder), never opened
            raise DeltaRefusal("ROLLBACK_UNREADABLE", f"{j} in this workspace is not a regular file (a named pipe, device or socket); it was not opened; nothing was checked")
    not_regular = _not_regular(root)                                             # R03-43 xf4 (IR43-S4-01): every non-regular entry, found without opening
    for q in not_regular:                                                        # one; one the history check would open (journal, interrupted-save
        if _history_member(q, js):                                               # copy, restart acknowledgement) refuses; any other is listed, not read
            raise DeltaRefusal("ROLLBACK_UNREADABLE", f"{q} in this workspace is not a regular file (a named pipe, device or socket); it was not opened; nothing was checked")
    for j in js:                                                   # this build; builds without the history decision read it as empty or complete
        fam = str(HP.family(root / j)["path"])                                 # IR41-S3-02: every journal of the workspace and every journal an
        if fam in seen:                                                        # interrupted-save copy names, not a fixed list; one row per history
            continue
        seen.add(fam)
        try:
            HP.check(root / j)
        except DeltaRefusal as exc:
            if exc.code not in ("HISTORY_MISSING", "HISTORY_INCOMPLETE", "HISTORY_MARKER_MISSING"):
                raise
            hist.append((str(pathlib.Path(fam).relative_to(root)), exc.code))
        except OSError as exc:                                                  # IR41-S4-03: typed, workspace-relative, never an absolute path
            raise DeltaRefusal("ROLLBACK_UNREADABLE", f"{pathlib.Path(fam).relative_to(root)} in this workspace cannot be read ({type(exc).__name__}); nothing was checked: make it readable, or move a copy you keep out of the workspace folder") from None
    try:
        recs = st.records()
    except DeltaRefusal as exc:
        if exc.code not in ("HISTORY_MISSING", "HISTORY_INCOMPLETE", "HISTORY_MARKER_MISSING"):
            raise
        recs = []
    def row(r, outcome, why, basis, fmt=None, **detail):
        rows.append({"kind": r.get("kind"), "id": r.get("id"), "revision": r.get("revision"), "name": r.get("name"), "format": fmt, "outcome": outcome, "why": why, "basis": basis, "detail": detail})
    def one(r, b):
        if r["kind"] == "SCHEDULE":
            fmt = b.get("schema")
            if fmt not in tg["calendar"]:
                row(r, "REFUSED", "CAL_FORMAT_NOT_READ", BASIS_TABLE, fmt)
            elif not tg["quotation"] and _unknown_quotation_words(b):                # R03-43 xc (WA-D6): a quotation word neither build declares
                cur, old = _word_readings({k: v for k, v in b.items() if k not in ("project", "derived_from")})
                row(r, "DIFFERENT_RESULT", "CAL_QUOTATION_WORD_NOT_READ", BASIS_XC, fmt, items=_unknown_quotation_words(b), current=cur, target=old)
            elif not tg["quotation"] and PC.undeclared_quotation({k: v for k, v in b.items() if k not in ("project", "derived_from")}):
                h = PC.quotation_history({k: v for k, v in b.items() if k not in ("project", "derived_from")})
                if h["changed"]:
                    row(r, "DIFFERENT_RESULT", "CAL_QUOTATION_MULTIPLIED", BASIS_TABLE, fmt, items=h["items"], current=_reading(h["current"]), target=_reading(h["before_r03_38"]))
            if fmt in tg["calendar"] and not tg.get("account_currency_disclosed"):   # R03-43 xf1: an opening account in another currency (read the same, not disclosed;
                                                                                 # R03-45 za: R03-43C and R03-44C disclose it, observed: no row)
                from v9.delta import fxdisclose as FXD
                acc = FXD.input_notes(b).get("account_currency_not_converted") or []
                if acc:
                    try:
                        w_ = PC.run({k: v for k, v in b.items() if k not in ("project", "derived_from")})
                        cur = f'{w_["status"]} {w_["worst"]["slack"]}'
                    except DeltaRefusal as exc:
                        cur = exc.code
                    row(r, "SILENTLY_IGNORED", "CAL_ACCOUNT_CURRENCY_NOT_DISCLOSED", BASIS_XF1, fmt, items=[a_["account"] for a_ in acc], current=cur, target=cur)
        elif r["kind"] == "FUNDING_PLAN":
            from v9.delta import fplan as FP
            sem = FP.sem(b)
            if sem not in tg["fplan"]:
                row(r, "REFUSED", "FUNDING_PLAN_SEMANTICS_NOT_READ", BASIS_SOURCE, sem)
            else:
                if tg.get("fplan_step_range") == "INT":                          # R03-42 wl: the plan is read; how its range search is described
                    _step_range(r, b, row)
                if tg.get("fplan_other_plan") == "PAGE_REFUSED" and blocked_by.get(b.get("project")) and cur_rev.get(r["id"]) == r.get("revision"):   # R03-43 xc
                    row(r, "REFUSED", "FUNDING_PAGE_REFUSED_BY_OTHER_PLAN", basis_x, blocked_by[b["project"]][0], plans=blocked_by[b["project"]])
                if tg.get("shares_not_determined") is False or not tg.get("fplan_read_time_r0344"):   # R03-45 za: readings the target does not make
                    _fplan_read_time(r, b, row, tg)
                mg = b.get("migration") if isinstance(b.get("migration"), dict) else {}
                if tg.get("migration_notes") is False and mg.get("from") == "yuclaw.financing/1" and (mg.get("fx_not_converted") or mg.get("not_migrated") or mg.get("not_migrated_fields")):
                    codes = sorted({x.get("code") or "OTHER" for x in (mg.get("not_migrated") or []) + (mg.get("not_migrated_fields") or []) if isinstance(x, dict)} | ({"FX_NOT_CONVERTED"} if mg.get("fx_not_converted") else set()))
                    row(r, "SILENTLY_IGNORED", "FUNDING_MIGRATION_NOTES_NOT_SHOWN", BASIS_ZA, None, items=codes)
        elif r["kind"] == "WB_RETURN" and b.get("kind") == "EXPORT" and (tg.get("wb_explain_sheet") is False or tg.get("wb_unit_check") is False):
            _wb_export(root, st, r, b, row, tg, basis_x)
        elif (r["kind"] == "BATCH" and b.get("completed_on_retry") and b.get("published") and tg.get("batch_retry_published") is False
              and cur_rev.get(r["id"]) == r.get("revision")):                   # R03-45 za: R03-44 yf completed the stopped attempt on retry
            row(r, "DIFFERENT_RESULT", "BATCH_COMPLETED_SHOWN_INTERRUPTED", BASIS_ZA, None, items=[(b.get("checkpoint") or {}).get("id")])
        elif r["kind"] == "NOTE" and b.get("schema") == "yuclaw.content-review-item/1" and not tg["content_review"]:
            row(r, "SILENTLY_IGNORED", "CONTENT_ITEM_NO_READER", BASIS_TABLE, b.get("schema"))
        elif r["kind"] == "NOTE" and b.get("schema") == "yuclaw.dated-evidence/1" and tg.get("dated_evidence") is None:      # IR42-303
            row(r, "SILENTLY_IGNORED", "DATED_EVIDENCE_NO_READER", BASIS_SOURCE, b.get("schema"))
        elif r["kind"] == "NOTE" and b.get("schema") == "yuclaw.dated-evidence/1" and tg.get("dated_evidence") == "PUBLISHED_ONLY":
            _dated_evidence(root, r, b, row)
        elif r["kind"] == "NOTE" and b.get("schema") == "yuclaw.etf-return-comparison/1" and tg.get("etf_class_rule") is None:  # IR42-303
            row(r, "SILENTLY_IGNORED", "ETF_RETURNS_NO_READER", BASIS_SOURCE, b.get("schema"))
        elif r["kind"] == "NOTE" and b.get("schema") == "yuclaw.etf-return-comparison/1" and tg.get("etf_class_rule") is False:
            _etf_returns(r, b, row)
        elif r["kind"] == "COMPANY_LINK" and not tg["link_state"]:
            row(r, "SILENTLY_IGNORED", "COMPANY_LINK_STATE_NOT_COMPUTED", BASIS_TABLE)
    blocked_by, cur_rev = {}, {}                                                # R03-43 xc: plans the target refuses, per project (latest revisions)
    basis_x = BASIS_XC42 if name == "R03-42C" else BASIS_ZA
    for r in recs:                                                              # R03-45 za: latest revision of every record (plans, batches)
        if isinstance(r.get("revision"), int) and r["revision"] >= cur_rev.get(r.get("id"), 0):
            cur_rev[r["id"]] = r["revision"]
    if tg.get("fplan_other_plan") == "PAGE_REFUSED":
        from v9.delta import fplan as FP_
        for r in recs:
            b = r.get("body")
            if r.get("kind") == "FUNDING_PLAN" and isinstance(b, dict) and cur_rev.get(r["id"]) == r.get("revision") and FP_.sem(b) not in tg["fplan"]:
                blocked_by.setdefault(b.get("project"), []).append(FP_.sem(b))
    for r in recs:
        b = r.get("body") or {}
        if not isinstance(b, dict):                                             # IR42-406: a body that is not an object is listed, never read as empty
            row(r, "NOT_ASSESSED", "RECORD_NOT_READABLE", BASIS_WL, type(b).__name__); continue
        try:
            one(r, b)
        except (AttributeError, TypeError, KeyError, ValueError, ArithmeticError):        # IR42-304: a malformed record is listed, never a crash
            row(r, "NOT_ASSESSED", "RECORD_NOT_READABLE", BASIS_WL, b.get("schema") if isinstance(b, dict) else type(b).__name__)
    if tg.get("pkg_component_check") is False:                                  # R03-43 xc: received project packages in packages/inbox
        _inbox_packages(root, rows, basis_x)
    for j, code in hist:
        if not tg["history_decision"] and j in NO_READER.get(name, ()):          # R03-42 wb (IR41-S4-04): the target has no reader for this file
            rows.append({"kind": "HISTORY", "id": None, "revision": None, "name": j, "format": None, "outcome": "SILENTLY_IGNORED", "why": "HISTORY_NO_READER", "basis": BASIS_SOURCE, "detail": {"code": code, "file": j}})
        elif not tg["history_decision"]:
            rows.append({"kind": "HISTORY", "id": None, "revision": None, "name": j, "format": None, "outcome": "DIFFERENT_RESULT", "why": "HISTORY_READ_AS_EMPTY", "basis": BASIS_SOURCE, "detail": {"code": code, "file": j}})
        elif not tg.get("controls_counted"):                                   # R03-42 wl: R03-41C refuses it on its pages AND on /controls, as this build does
            continue
        elif j == "theses/theses.jsonl":                                       # IR41-S3-03: R03-40C's /controls already refuses a LOST thesis journal
            if code == "HISTORY_INCOMPLETE":                                    # (29d0b789); a shorter copy put back is counted there (thesis packages refuse it)
                rows.append({"kind": "HISTORY", "id": None, "revision": None, "name": j, "format": None, "outcome": "DIFFERENT_RESULT", "why": "HISTORY_COUNTED_ON_CONTROLS_THESES",
                             "basis": "IR41-S2-01 / IR41-S3-03 (fixed after R03-40C)", "detail": {"code": code, "file": j}})
        elif j in CONTROLS_COUNTED:                                            # R03-40C: its stores refuse, but its /controls counts (and a thesis package's
            rows.append({"kind": "HISTORY", "id": None, "revision": None, "name": j, "format": None, "outcome": "DIFFERENT_RESULT", "why": "HISTORY_COUNTED_ON_CONTROLS",   # controls.json) count it
                         "basis": "IR41-S1-04 / IR41-S2-01 (fixed after R03-40C)", "detail": {"code": code, "file": j}})
    from v9.delta import thesis as TH
    for q in TH.ThesisStore(root / "theses").records() if (root / "theses" / "theses.jsonl").exists() and not any(j == "theses/theses.jsonl" for j, _ in hist) else []:
        fmt = (q.get("spec") or {}).get("schema")
        if fmt not in tg["spec"]:
            rows.append({"kind": "QUESTION", "id": q.get("thesis_id"), "revision": q.get("version"), "name": None, "format": fmt, "outcome": "REFUSED", "why": "QUESTION_FORMAT_NOT_READ", "basis": BASIS_TABLE, "detail": {}})
    for j in sorted((root / "scenarios").glob("scenarios*.jsonl")):              # R03-42 wb: the scenario journals' own folder only (a copy elsewhere is not read)
        if j.name in SCN and j.name not in tg["scenario"]:
            n = sum(1 for ln in _read(j).splitlines() if ln.strip())
            if n:
                rows.append({"kind": "SCENARIO", "id": None, "revision": None, "name": str(j.relative_to(root)), "format": SCN[j.name], "outcome": "REFUSED", "why": "SCENARIO_FORMAT_NOT_READ", "basis": BASIS_TABLE, "detail": {"lines": n, "file": str(j.relative_to(root))}})
    # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): formats this build added after every established target was sealed. research-record/2
    # (ENG-R0352-08): each line in that format is a record the target does not read; every established target's research.py raises
    # RESEARCH_SCHEMA on it and so refuses the whole research history (sealed sources; R03-51C also observed on a disposable copy, B). desk/START_DEFAULTS.json (yuclaw.start-defaults/1, XP-PRIVATE-DEFAULT-01): the
    # target has no reader and starts with its usual profile. A target that reads either declares it in TARGETS ("research_record",
    # "start_defaults"); none does. The counts come from the file bytes; nothing is opened for writing.
    rj = root / "review" / "research.jsonl"
    if not _special(rj) and rj.is_file():
        n2 = sum(1 for x in _lenient_lines(rj) if isinstance(x, dict) and x.get("schema") == "yuclaw.research-record/2")
        if n2 and "yuclaw.research-record/2" not in tg.get("research_record", ("yuclaw.research-record/1",)):
            rows.append({"kind": "RESEARCH", "id": None, "revision": None, "name": "review/research.jsonl", "format": "yuclaw.research-record/2", "outcome": "REFUSED",
                         "why": "RESEARCH_FORMAT_NOT_READ", "basis": BASIS_SOURCE + " (research.py of every established target raises RESEARCH_SCHEMA on an unknown record format); R03-51C also observed (R03-52 rollback rehearsal, operation B)",
                         "detail": {"lines": n2, "file": "review/research.jsonl"}})
    sd = root / "START_DEFAULTS.json"
    if not tg.get("start_defaults") and not _special(sd) and (sd.is_file() or sd.is_symlink()):
        from v9.delta import startrec as SR_
        try:
            cur = (SR_.workspace_default(root) or {}).get("profile")
        except DeltaRefusal:
            cur = None
        if cur:
            rows.append({"kind": "START_SETTING", "id": None, "revision": None, "name": "START_DEFAULTS.json", "format": "yuclaw.start-defaults/1", "outcome": "SILENTLY_IGNORED",
                         "why": "START_SETTING_NOT_READ", "basis": BASIS_SOURCE, "detail": {"current": cur, "file": "START_DEFAULTS.json"}})
        else:
            rows.append({"kind": "START_SETTING", "id": None, "revision": None, "name": "START_DEFAULTS.json", "format": None, "outcome": "NOT_ASSESSED",
                         "why": "RECORD_NOT_READABLE", "basis": BASIS_WL, "detail": {"file": "START_DEFAULTS.json"}})
    by = {}
    for x in rows:
        by[x["outcome"]] = by.get(x["outcome"], 0) + 1
    stale = unassessed_tables(name)                                             # R03-45 za: kinds never observed with this target's reader
    verdict = "UNSAFE" if rows else ("CANNOT_DETERMINE" if stale else "NO_KNOWN_DIFFERENCE")
    return {"schema": "yuclaw.rollback-check/1", "operation": "B (open this workspace with an older application)", "target": dict({"build": name, "identity_checked": how}, **{k: tg[k] for k in ("candidate", "commit", "wheel_sha256")}),
            "verdict": verdict, "counts": by, "records": rows, "scope": list(SCOPE),
            "evidence": {"assessed_tables": sorted(ASSESSED_TABLES.get(name, ())), "not_assessed_tables": stale, "basis": BASIS_ZA},
            "not_assessed_copies": [{"file": j} for j in other],                 # R03-42 wb (IR41-S4-02): listed, never deciding the verdict
            "not_opened": [{"file": q, "why": "NOT_A_REGULAR_FILE"} for q in not_regular],   # R03-43 xf4 (IR43-S4-01): listed, never opened
            "operation_a": "restore the target together with the snapshot of this workspace taken before the upgrade; keep this workspace separately",
            "never": "no listed record is deleted, rewritten or relabelled to make this check pass", "written": "NOTHING"}


def text(res: dict, lang: str = "en") -> str:
    t = T["fr" if lang == "fr" else "en"]; tg = res["target"]["build"]; out = []
    v = res["verdict"]
    out.append(t["UNSAFE"].format(target=tg, n=len(res["records"])) if v == "UNSAFE" else
               t["CANNOT_DETERMINE"].format(target=tg, tables=", ".join((res.get("evidence") or {}).get("not_assessed_tables") or [])) if v == "CANNOT_DETERMINE" else t["NO_KNOWN_DIFFERENCE"].format(target=tg))
    for x in res["records"]:
        d = x["detail"]
        why = t[x["why"]].format(target=tg, fmt=x.get("format"), old=_lang_num(d.get("target"), lang), cur=_lang_num(d.get("current"), lang), n=d.get("lines"), file=d.get("file"), items=", ".join(str(i) for i in d.get("items") or []))
        ident = f'{x["kind"]} {x["id"]}@{x["revision"]}' if x["id"] else f'{x["kind"]} {x["name"]}'
        out.append(f"- {ident}{chr(0xa0) if lang == 'fr' else ''}: {t[x['outcome']]} — {why}")        # IR41-S2-06: French no-break space before ':'
    if res.get("not_assessed_copies"):
        out.append(t["copies"] + ("\u00a0; " if lang == "fr" else "; ").join(x["file"] for x in res["not_assessed_copies"]))
    if res.get("not_opened"):                                                   # R03-43 xf4 (IR43-S4-01)
        out.append(t["not_opened"] + ("\u00a0; " if lang == "fr" else "; ").join(x["file"] for x in res["not_opened"]))
    out.append(t["a"].format(target=tg)); out.append(t["scope"] + ("\u00a0; " if lang == "fr" else "; ").join(SCOPE_FR if lang == "fr" else res["scope"])); out.append(t["nothing"])
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- R03-43 xc (R0342-WB-04): operation A, which snapshot is being restored
# A digest proves that a folder's bytes are the bytes that were recorded; it does not say WHICH workspace was recorded: another workspace checked
# against its own .sha256 passes. The only identity a workspace has is its saved history: every YUCLAW history file is append-only, so the
# snapshot of THIS workspace taken before an upgrade holds, at each product history location, a byte-for-byte beginning of the same file in this
# workspace. An unrelated workspace (even one whose snapshot and checksum are individually valid) does not. When the snapshot holds no saved
# history at all, nothing ties it to this workspace and the check says it CANNOT tell; it never claims an identity it did not establish.
SNAP_T = {"en": {"BOUND": "The snapshot's saved histories ({n} file(s)) are each the beginning of the same file in this workspace: it was taken from this workspace's history (a workspace whose histories are byte-identical could not be told apart){dg}. This does not prove which build wrote it: compare the build and counts with your note.",
                 "NOT_BOUND": "Do not restore this snapshot: it is not a snapshot of this workspace's history ({why}). Nothing was changed.",
                 "CANNOT_PROVE": "This snapshot cannot be tied to this workspace: {why}. A matching digest would only show that its bytes are the recorded bytes, not which workspace they came from. Nothing was changed.",
                 "DIGEST_MISMATCH": "its digest {got} is not the recorded digest {exp}", "DIVERGES": "{file} differs from this workspace's {file} at byte {at}",
                 "MISSING_IN_WORKSPACE": "{file} is in the snapshot but not in this workspace", "LONGER_THAN_WORKSPACE": "{file} in the snapshot is longer than in this workspace ({a} > {b} bytes)",
                 "NO_HISTORY": "the snapshot holds no saved history file", "dg": " and its digest is the recorded one", "nodg": " (no recorded digest was given: the bytes were not checked against one)",
                 "build": "Build identity: not recorded in the snapshot.", "counts": "Records in the snapshot: {c}.", "nothing": "Nothing was written."},
          "fr": {"BOUND": "Les historiques enregistrés de la copie ({n} fichier(s)) sont chacun le début du même fichier dans cet espace de travail : elle a été prise sur l’historique de cet espace (un espace dont les historiques sont identiques octet pour octet ne pourrait pas en être distingué){dg}. Cela ne prouve pas quelle version l’a écrite : comparez la version et les nombres d’enregistrements avec votre note.",
                 "NOT_BOUND": "Ne restaurez pas cette copie : ce n’est pas une copie de l’historique de cet espace de travail ({why}). Rien n’a été modifié.",
                 "CANNOT_PROVE": "Cette copie ne peut pas être rattachée à cet espace de travail : {why}. Une empreinte concordante montrerait seulement que ses octets sont ceux qui ont été enregistrés, pas de quel espace ils viennent. Rien n’a été modifié.",
                 "DIGEST_MISMATCH": "son empreinte {got} n’est pas l’empreinte enregistrée {exp}", "DIVERGES": "{file} diffère du fichier {file} de cet espace à l’octet {at}",
                 "MISSING_IN_WORKSPACE": "{file} est dans la copie mais pas dans cet espace de travail", "LONGER_THAN_WORKSPACE": "{file} est plus long dans la copie que dans cet espace ({a} > {b} octets)",
                 "NO_HISTORY": "la copie ne contient aucun fichier d’historique enregistré", "dg": " et son empreinte est celle qui a été enregistrée", "nodg": " (aucune empreinte enregistrée n’a été fournie : les octets n’ont pas été comparés à une empreinte)",
                 "build": "Version : non enregistrée dans la copie.", "counts": "Enregistrements dans la copie : {c}.", "nothing": "Rien n’a été écrit."}}


# R03-43 xf2 (IR43-S2-06), restated by xf3 (IR43-S3-01): BOUND_WITH_LOSS only when every history file of the snapshot also exists here, none
# diverges, at least one is a byte-for-byte beginning of the same file here and each other one is shortened here (the file here is a beginning of
# the snapshot's). A history file the snapshot holds and this workspace does not is NOT_BOUND (05af206c rule): a file missing here cannot be told
# apart from one this workspace never had (another workspace's first project). The text never asserts where the snapshot came from.
# When no history is left that is a beginning, the check cannot tie the snapshot (CANNOT_PROVE).
SNAP_T["en"].update({"BOUND_WITH_LOSS": "Every saved history file of the snapshot also exists in this workspace and none differs: {n} of them are each the byte-for-byte beginning of the same file here{dg}, "
                     "and {m} are shortened here (the file here is a beginning of the snapshot's): {lost}. This is what this workspace's own snapshot looks like after this workspace lost records; "
                     "it does not show which workspace the snapshot came from (a workspace copied from the same history would give the same result). "
                     "Restoring the snapshot puts back what it holds; records written here after the snapshot into the shortened files cannot be recovered from it. This does not prove which build wrote it: compare the build and counts with your note.",
                     "lost_MISSING_IN_WORKSPACE": "{file} (missing here)", "lost_LONGER_THAN_WORKSPACE": "{file} ({b} of its {a} bytes left here)",
                     # R03-43 xf3 (IR43-S3-01): a history file the snapshot holds and this workspace does not
                     "NOT_BOUND_MISSING": "Do not restore this snapshot: it cannot be shown to be this workspace's history ({why}). A history file that is missing here cannot be told apart from one this workspace never had, "
                                          "so the snapshot is treated as another workspace's. Nothing was changed."})
SNAP_T["fr"].update({"BOUND_WITH_LOSS": "Chaque fichier d’historique enregistré de la copie existe aussi dans cet espace de travail et aucun ne diffère\u00a0: {n}\u00a0d’entre eux sont chacun le début, octet pour octet, du même fichier ici{dg}, "
                     "et {m} sont raccourcis ici (le fichier d’ici est un début de celui de la copie)\u00a0: {lost}. C’est ce que montre la copie de cet espace de travail après une perte d’enregistrements ici\u00a0; "
                     "cela ne montre pas de quel espace de travail vient la copie (un espace copié à partir du même historique donnerait le même résultat). "
                     "Restaurer la copie remet ce qu’elle contient\u00a0; les enregistrements écrits ici après la copie dans les fichiers raccourcis ne peuvent pas être récupérés à partir d’elle. Cela ne prouve pas quelle version l’a écrite\u00a0: comparez la version et les nombres d’enregistrements avec votre note.",
                     "lost_MISSING_IN_WORKSPACE": "{file} (absent ici)", "lost_LONGER_THAN_WORKSPACE": "{file} ({b}\u00a0octets sur {a} restent ici)",
                     "NOT_BOUND_MISSING": "Ne restaurez pas cette copie\u00a0: rien ne montre qu’elle soit l’historique de cet espace de travail ({why}). Un fichier d’historique absent ici ne peut pas être distingué d’un fichier que cet espace n’a jamais eu\u00a0; "
                                          "la copie est donc traitée comme celle d’un autre espace. Rien n’a été modifié."})


def folder_digest(folder) -> str:
    """The digest the rollback procedure records (operation A, step 1): (cd F && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256).
    Symbolic links are not followed (find -type f does not list them)."""
    import hashlib
    root = pathlib.Path(folder); rows = []
    for p in root.rglob("*"):
        if p.is_symlink() or not p.is_file():
            continue
        rows.append(("./" + p.relative_to(root).as_posix()).encode("utf-8", "surrogateescape"))
    h = hashlib.sha256()
    for rel in sorted(rows):
        h.update(hashlib.sha256(_read(root / rel[2:].decode("utf-8", "surrogateescape"))).hexdigest().encode() + b"  " + rel + b"\n")
    return h.hexdigest()


def _expected_digest(v) -> str | None:
    """A recorded digest: the hex itself, or the content of the .sha256 file the procedure writes ('<hex>  -')."""
    if v in (None, ""):
        return None
    s = str(v).strip()
    p = pathlib.Path(s).expanduser()
    is_hex = len(s) == 64 and all(c in "0123456789abcdefABCDEF" for c in s)
    if not is_hex and p.is_file():                                         # R03-48 lead (WV-P03): a .sha256 file whose PATH is 64 characters long was
        # taken for the digest itself and refused; only 64 hex characters are a digest, anything else that names a file is read
        try:
            s = _read(p).decode("utf-8", errors="replace").strip()
        except OSError as exc:
            raise DeltaRefusal("ROLLBACK_SNAPSHOT", f"the recorded digest file cannot be read ({type(exc).__name__}); nothing was checked") from None
    s = s.split()[0].lower() if s.split() else ""
    if len(s) != 64 or any(c not in "0123456789abcdef" for c in s):
        raise DeltaRefusal("ROLLBACK_SNAPSHOT", "the recorded digest is not a 64-character SHA-256 value (or a .sha256 file holding one); nothing was checked")
    return s


def bind_snapshot(snapshot, workspace, expected_sha256=None) -> dict:
    """Operation A, before restoring: is `snapshot` a snapshot of THIS workspace's history? Reads only; writes nothing.
    verdict BOUND (every saved history in the snapshot is a byte-for-byte beginning of the same file here, and the recorded digest matches when
    given), NOT_BOUND (a history diverges, the digest differs, or - R03-43 xf3, IR43-S3-01 - the snapshot holds a history file this workspace
    does not have: a file missing here cannot be told apart from a file this workspace never had), BOUND_WITH_LOSS (every history file of the
    snapshot also exists here, none diverges, at least one is a byte-for-byte beginning of the same file here, and each of the others is
    shortened here: the file here is a beginning of the snapshot's; this says nothing about where the snapshot came from) or CANNOT_PROVE (no
    saved history in the snapshot, or none left here that is a beginning: nothing ties it to this workspace)."""
    try:
        sroot = _desk_root(snapshot)
    except DeltaRefusal:
        raise DeltaRefusal("ROLLBACK_SNAPSHOT", f"{pathlib.Path(snapshot).name or snapshot} is not a readable YUCLAW workspace snapshot (no desk/DESK.json); nothing was checked") from None
    wroot = _desk_root(workspace)
    if sroot.resolve() == wroot.resolve():
        raise DeltaRefusal("ROLLBACK_SNAPSHOT", "the snapshot and the workspace are the same folder; give the snapshot copy and the current workspace; nothing was checked")
    exp = _expected_digest(expected_sha256)
    sfolder = sroot.parent if sroot.name == "desk" else sroot
    try:
        got = folder_digest(sfolder)
    except OSError as exc:
        raise DeltaRefusal("ROLLBACK_SNAPSHOT", f"a file of the snapshot cannot be read ({type(exc).__name__}); nothing was checked") from None
    files, problems = [], []
    wfolder = wroot.resolve()                                                    # the live desk, where the histories are
    winodes = []                                                                 # R03-43 xf3 (IR43-S3-07): (device, inode) of the live files, read once
    for rel in sorted(set(locations()) | {j for j in _discovered(sroot) if _located(j)}):
        a = sroot / rel
        if _linked(sfolder, a, wfolder):                                        # R03-43 xf2 (IR43-S2-07): a snapshot holds its own bytes
            raise DeltaRefusal("ROLLBACK_SNAPSHOT_LINK", f"{rel} in the snapshot is a symbolic link or lies inside this workspace: a snapshot must hold its own copies of the history files; nothing was checked")
        for side, q in (("the snapshot", a), ("this workspace", wroot / rel)):   # R03-43 xf3 (IR43-S3-09): never open a named pipe, device or socket
            if _special(q):
                raise DeltaRefusal("ROLLBACK_SNAPSHOT", f"{rel} in {side} is not a regular file (a named pipe, device or socket); it was not opened; nothing was checked")
        if _hard_linked(a, wfolder, winodes):                                   # R03-43 xf3 (IR43-S3-07): a hard link to a live file grows with it
            raise DeltaRefusal("ROLLBACK_SNAPSHOT_LINK", f"{rel} in the snapshot is a hard link to a file of this workspace (the same file): a snapshot must hold its own copies of the history files; nothing was checked")
        if not a.is_file():
            continue
        try:
            sa = _read(a)
        except OSError as exc:
            raise DeltaRefusal("ROLLBACK_SNAPSHOT", f"{rel} in the snapshot cannot be read ({type(exc).__name__}); nothing was checked") from None
        if not sa.strip():
            continue
        b = wroot / rel; row = {"file": rel, "snapshot_bytes": len(sa)}
        if not b.is_file():
            row["state"] = "MISSING_IN_WORKSPACE"
        else:
            try:
                sb = _read(b)
            except OSError as exc:
                raise DeltaRefusal("ROLLBACK_UNREADABLE", f"{rel} in this workspace cannot be read ({type(exc).__name__}); nothing was checked") from None
            row["workspace_bytes"] = len(sb)
            if len(sa) > len(sb) and sa[:len(sb)] == sb:
                row["state"] = "LONGER_THAN_WORKSPACE"                          # the workspace file is a beginning of the snapshot's: shortened here
            elif len(sa) > len(sb):
                row["state"] = "DIVERGES"; row["at"] = next(i for i in range(len(sb)) if sa[i] != sb[i])
            elif sb[:len(sa)] != sa:
                row["state"] = "DIVERGES"; row["at"] = next(i for i in range(len(sa)) if sa[i] != sb[i])
            else:
                row["state"] = "PREFIX"
        files.append(row)
        if row["state"] != "PREFIX":
            problems.append(row)
    counts = {}
    for r in _lenient_lines(sroot / "review" / "research.jsonl"):
        rr = r.get("record") if isinstance(r, dict) else None                  # R03-43 xf2 (IR43-S2-05): a line of an unexpected shape
        k = (rr if isinstance(rr, dict) else r if isinstance(r, dict) else {}).get("kind")        # ({"record": "x"}, a list, a number) is not counted
        if isinstance(k, str) and k:
            counts[k] = counts.get(k, 0) + 1
    th = len(_lenient_lines(sroot / "theses" / "theses.jsonl"))
    if th:
        counts["THESIS_VERSIONS"] = th
    if exp is not None and exp != got:
        verdict, reason = "NOT_BOUND", {"code": "DIGEST_MISMATCH", "got": got, "expected": exp}
    elif any(x["state"] == "DIVERGES" for x in problems):
        x = next(x for x in problems if x["state"] == "DIVERGES"); verdict, reason = "NOT_BOUND", {"code": x["state"], **x}
    elif any(x["state"] == "MISSING_IN_WORKSPACE" for x in problems):          # R03-43 xf3 (IR43-S3-01): a history file this workspace does not
        x = next(x for x in problems if x["state"] == "MISSING_IN_WORKSPACE")    # have cannot be told apart from one it never had (another
        verdict, reason = "NOT_BOUND", {"code": x["state"], **x}                # workspace's first project): never a loss here, never bound
    elif problems and len(problems) < len(files):                               # R03-43 xf2 (IR43-S2-06): the rest are prefixes here
        verdict, reason = "BOUND_WITH_LOSS", {"code": problems[0]["state"], **problems[0]}
    elif problems:
        verdict, reason = "CANNOT_PROVE", {"code": problems[0]["state"], **problems[0]}
    elif not files:
        verdict, reason = "CANNOT_PROVE", {"code": "NO_HISTORY"}
    else:
        verdict, reason = "BOUND", None
    return {"schema": "yuclaw.rollback-snapshot-binding/1", "operation": "A (restore the older application with this workspace's pre-upgrade snapshot)", "verdict": verdict, "reason": reason,
            "digest": {"snapshot": got, "recorded": exp, "checked": exp is not None, "matches": None if exp is None else exp == got},
            "histories": files, "workspace_loss": [{"file": x["file"], "state": x["state"]} for x in problems] if verdict == "BOUND_WITH_LOSS" else [], "snapshot_counts": counts, "build_identity": "NOT_RECORDED_IN_SNAPSHOT",
            "identity_basis": "append-only saved histories: each snapshot history must be a byte-for-byte beginning of the same file in this workspace",
            "limits": ["a snapshot with no saved history cannot be tied to any workspace (CANNOT_PROVE)", "two workspaces whose saved histories are byte-identical cannot be told apart", "the build that wrote the snapshot is not recorded in it: compare with the note kept beside the .sha256",
                       "BOUND says the snapshot's histories are this workspace's earlier histories; it does not say the snapshot is complete beyond what the recorded digest covers"],
            "written": "NOTHING"}


def _linked(sfolder, a, wfolder) -> bool:
    """True when a snapshot member (or a folder on its way from the snapshot folder) is a symbolic link, or the member resolves inside the live
    workspace's desk folder. folder_digest does not follow links (find -type f), so such a member would be compared with bytes the digest never covered."""
    cur = pathlib.Path(sfolder)
    for part in pathlib.Path(a).relative_to(sfolder).parts:
        cur = cur / part
        if cur.is_symlink():
            return True
        if not cur.exists():
            return False
    try:
        return pathlib.Path(a).resolve().is_relative_to(wfolder)
    except (OSError, RuntimeError):
        return True


def _special(p) -> bool:
    """R03-43 xf3 (IR43-S3-09): True when `p` exists and is neither a regular file nor a folder (a named pipe, device or socket, followed
    through a link): opening it could block or read a stream, so the check refuses instead of opening it."""
    import stat
    try:
        m = os.stat(p).st_mode
    except (OSError, ValueError):
        return False
    return not (stat.S_ISREG(m) or stat.S_ISDIR(m))


def _read(p) -> bytes:
    """R03-43 xf4 (IR43-S4-01): EVERY file this module reads is read here: only a regular file is opened (history_presence.read_regular: stat
    before opening, non-blocking open, fstat of the open descriptor). A named pipe, device or socket raises NotRegularFile (an OSError), never blocks."""
    from v9.delta import history_presence as HP
    return HP.read_regular(p)


def _not_regular(root) -> list[str]:
    """R03-43 xf4 (IR43-S4-01): every entry of the folder (no link followed into another folder) that is neither a regular file nor a folder,
    also through a symbolic link: a named pipe, device or socket. Found with lstat/stat only; none is opened."""
    import stat
    root = pathlib.Path(root); out = []
    for dp, dn, fn in os.walk(root, followlinks=False):
        for n in fn + [d for d in dn if os.path.islink(os.path.join(dp, d))]:
            q = os.path.join(dp, n)
            try:
                m = os.stat(q).st_mode
            except (OSError, ValueError):
                continue                                                         # a dangling link opens nothing
            if not (stat.S_ISREG(m) or stat.S_ISDIR(m)):
                out.append(pathlib.Path(q).relative_to(root).as_posix())
    for rel in sorted({str(pathlib.PurePosixPath(x).parent) for x in locations()} - {"."}):   # R03-43 xf5 (IR43-S5-01): a history folder the walk
        cur, linked = root, False                                                # does not enter (it, or a folder above it, is a symbolic link) is
        for part in pathlib.PurePosixPath(rel).parts:                            # listed one level deep, stat through the path: the journals, copies
            cur = cur / part; linked = linked or cur.is_symlink()                # and acknowledgements the stores read there are never missed
        if not linked:
            continue
        seen = 0                                                                 # R03-44 lead (IR43-S6-06): the whole linked folder, not one level (no
        for dp, dn, fn in os.walk(cur, followlinks=False):                       # further link followed), bounded; stat only, nothing opened
            for n in fn + [d for d in dn if os.path.islink(os.path.join(dp, d))]:
                seen += 1
                if seen > MAX_LINKED_ENTRIES:
                    break
                try:
                    m = os.stat(os.path.join(dp, n)).st_mode
                except (OSError, ValueError):
                    continue
                if not (stat.S_ISREG(m) or stat.S_ISDIR(m)):
                    out.append(f"{rel}/{pathlib.Path(dp, n).relative_to(cur).as_posix()}")
            if seen > MAX_LINKED_ENTRIES:
                break
    return sorted(set(out))


MAX_LINKED_ENTRIES = 200000


def _history_member(rel: str, js) -> str | None:
    """The checked history whose reading opens `rel` (the journal itself, an interrupted-save copy of it or a restart acknowledgement of its
    history), or None. Decided by name beside the journal, as history_presence lists them, never by a list of known bad places."""
    from v9.delta import history_presence as HP
    r = pathlib.PurePosixPath(rel)
    for j in js:
        pj = pathlib.PurePosixPath(j); fam = pathlib.PurePosixPath(HP.family(pathlib.Path(j))["path"].as_posix())
        if r.parent != pj.parent:
            continue
        m = HP._Q.match(r.name); pre = HP.ack_base(fam) + ".history-restart-"            # R03-43 xf5 (IR43-S5-04): the readers' own patterns
        if r.name == pj.name or (m and m.group("name") == pj.name) or (r.name.startswith(pre) and r.name.endswith(".json") and r.name[len(pre):-5].isdecimal()):
            return j                                                             # (interrupted_copies: _Q; ack_files: <base>.history-restart-<n>.json)
    return None


def _hard_linked(a, wfolder, cache: list) -> bool:
    """R03-43 xf3 (IR43-S3-07): True when the snapshot member `a` is the same file as a file of the live workspace desk (same device and inode,
    e.g. a 'snapshot' made with cp -al or rsync --link-dest against the live folder). Such a member is appended to in place with the workspace,
    so it holds records written after the snapshot. A member hard-linked only to files outside this workspace is not refused here."""
    try:
        st = os.lstat(a)
    except (OSError, ValueError):
        return False
    if st.st_nlink < 2:
        return False
    if not cache:
        ids = set()
        for dp, _dn, fn in os.walk(wfolder, followlinks=False):
            for f in fn:
                try:
                    w = os.lstat(os.path.join(dp, f))
                except OSError:
                    continue
                if w.st_nlink > 1:
                    ids.add((w.st_dev, w.st_ino))
        cache.append(ids)
    return (st.st_dev, st.st_ino) in cache[0]


def _lenient_lines(p) -> list:
    import json
    if _special(p):                                                              # R03-43 xf3 (IR43-S3-09): never opened (bind_snapshot refused first)
        return []
    try:
        raw = _read(p)
    except OSError:
        return []
    out = []
    for ln in raw.split(b"\n"):
        try:
            out.append(json.loads(ln))
        except (ValueError, RecursionError):                                     # R03-43 xf2: a deeply nested line is unreadable, not a crash
            continue
    return out


def snapshot_text(res: dict, lang: str = "en") -> str:
    t = SNAP_T["fr" if lang == "fr" else "en"]; r = res.get("reason") or {}
    def why():
        c = r.get("code")
        if c == "DIGEST_MISMATCH":
            return t[c].format(got=r["got"][:12] + "…", exp=r["expected"][:12] + "…")
        if c == "DIVERGES":
            return t[c].format(file=r["file"], at=r["at"])
        if c == "LONGER_THAN_WORKSPACE":
            return t[c].format(file=r["file"], a=r["snapshot_bytes"], b=r["workspace_bytes"])
        return t[c].format(file=r.get("file")) if c in t else str(c)
    v = res["verdict"]
    sep = " ; " if lang == "fr" else "; "
    if v == "BOUND_WITH_LOSS":
        rows = {x["file"]: x for x in res["histories"]}; lost = [rows[x["file"]] for x in res.get("workspace_loss") or []]
        head = t[v].format(n=len(res["histories"]) - len(lost), m=len(lost), dg=t["dg"] if res["digest"]["checked"] else t["nodg"],
                           lost=sep.join(t["lost_" + x["state"]].format(file=x["file"], a=x.get("snapshot_bytes"), b=x.get("workspace_bytes")) for x in lost))
    else:
        head = (t["BOUND"].format(n=len(res["histories"]), dg=t["dg"] if res["digest"]["checked"] else t["nodg"]) if v == "BOUND"
                else t["NOT_BOUND_MISSING"].format(why=why()) if v == "NOT_BOUND" and r.get("code") == "MISSING_IN_WORKSPACE" else t[v].format(why=why()))
    cnt = sep.join(f"{k} {n}" for k, n in sorted(res["snapshot_counts"].items())) or "0"
    return "\n".join([head, t["build"], t["counts"].format(c=cnt), t["nothing"]]) + "\n"
