"""R03-44 ym (order §24; SUP-R0343-03): tests run on synthetic fixtures; the real desk is named only by opt-in REAL_RECORD_PROPERTY
tests (worker check (Claude)). unittest-compatible; static reading of the test sources only.

1. tests/real_record_inventory.py classifies a mention of the real desk/research: allowed only inside a test whose skip decorator
   requires YUCLAW_TESTS_PRIVATE_DATA=1 and states REAL_RECORD_PROPERTY (inline, a module marker, or a class decorator), or inside a
   module helper used only by such tests. Every other mention is an ordinary use.
2. No test file has an ordinary use (the R03-43 STILL_REAL list is empty), the set of opt-in tests may only shrink, and each one names
   its synthetic twin in its skip reason.
3. The fixture helpers written for the conversion never name the private project."""
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)) if str(HERE) not in sys.path else None
import real_record_inventory as RI  # noqa: E402

P = 'RUN = pathlib.Path("/nonexistent/yuclaw-test-home/' + RI.PROJECT_MARK + '/20261029/run")\n'          # composed: this file itself never names the project
OPT = 'import os\n@pytest.mark.skipif(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1", reason="REAL_RECORD_PROPERTY: x; synthetic twin: t")\n'
# The opt-in REAL_RECORD_PROPERTY tests at the end of R03-44 ym (each has a passing synthetic twin). May only shrink.
KNOWN_OPT_IN = {
    ("test_v10_cnq_connected.py", "test_c1_old_condition_new_draft_and_like_for_like_attribution"), ("test_v10_cnq_connected.py", "test_c2_witness_page_template_and_package_agree"),
    ("test_v10_cnq_connected.py", "test_c3_q2_basis_workbook_is_refused_and_left_byte_identical"),
    ("test_v10_corrections.py", "test_isolated_application_keeps_original_and_needs_a_matching_preview"), ("test_v10_corrections.py", "test_page_states_both_choices_in_both_languages"),
    ("test_v10_corrections.py", "test_real_aem_finding_is_citation_only_and_real_records_unchanged"),
    ("test_v10_globalx.py", "test_archived_packet_identity_and_owner_snapshot_preserved"), ("test_v10_impact.py", "test_t6_exposure_bases_dates_and_no_return_claim"),
    ("test_v10_notebook.py", "test_real_notebooks_blackrock_combined_globalx_bases_and_language_switch"),
    ("test_v10_owner_packet.py", "test_real_packet_is_pending_source_linked_and_separates_kinds"), ("test_v10_owner_packet.py", "test_real_packet_pages_open_the_existing_record_in_both_languages"),
    ("test_v10_package_drafts.py", "DraftObjectsInPackages.test_real_r0310_example_packages_still_read"),
    ("test_v10_period_identity.py", "test_p2_cnq_decomposition_stays_a_draft_and_reconciles_at_full_precision"),
    ("test_v10_r0312_portable.py", "TestRealReports.test_nov8_delivered_with_receipt_but_still_refused"),
    ("test_v10_r0312_portable.py", "TestRealReports.test_nov9_delivered_valid_unbound_and_embedded_pending_is_preserved"),
    ("test_v10_r0312_source.py", "TestReal.test_a_filing_outside_the_fetch_logs_is_now_reachable_by_its_hash"),
    ("test_v10_r0312_source.py", "TestReal.test_a_ledger_fact_opens_its_own_bytes_at_its_recorded_position"),
    ("test_v10_r0312_source.py", "TestReal.test_citation_without_a_pin_stays_unpinned_on_the_real_review_item"),
    ("test_v10_watch_adapter.py", "test_real_nov6_report_outcome_is_recorded_honestly")}
HELPERS = ("ym_fx_g1.py", "ym_fx_g2.py", "ym_fx_g3.py", "ym_fx_g4.py", "ym_fx_g5.py", "pg16_harness.py")


class Scanner(unittest.TestCase):
    def test_an_ordinary_read_or_copy_is_flagged(self):
        s = P + 'def test_x(tmp_path):\n    shutil.copytree(RUN / "desk", tmp_path / "desk")\n'
        self.assertEqual(RI.scan_source(s)["other_lines"], [3])

    def test_inline_marker_and_class_opt_in_are_allowed(self):
        inline = P + OPT + 'def test_r():\n    K.Desk(RUN / "desk")\n'
        self.assertEqual((RI.scan_source(inline)["opt_in"], RI.scan_source(inline)["other_lines"]), (["test_r"], []))
        marker = P + 'import os\nreal = pytest.mark.skipif(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1" or not (RUN / "desk").exists(), reason="REAL_RECORD_PROPERTY: y; twin")\n@real\ndef test_m():\n    K.Desk(RUN / "desk")\n'
        self.assertEqual((RI.scan_source(marker)["opt_in"], RI.scan_source(marker)["other_lines"]), (["test_m"], []))
        cls = P + OPT + 'class TestReal:\n    def d(self):\n        return K.Desk(RUN / "desk")\n    def test_a(self):\n        pass\n'
        self.assertEqual((RI.scan_source(cls)["opt_in"], RI.scan_source(cls)["other_lines"]), (["TestReal.test_a"], []))

    def test_a_helper_is_allowed_only_while_no_ordinary_test_uses_it(self):
        helper = P + 'def _real():\n    return K.Desk(RUN / "desk")\n' + OPT + 'def test_r():\n    _real()\n'
        self.assertEqual(RI.scan_source(helper)["other_lines"], [])
        shared = helper + 'def test_ordinary():\n    _real()\n'
        self.assertEqual(RI.scan_source(shared)["other_lines"], [3])

    def test_a_skip_without_the_opt_in_and_the_reason_is_not_an_exemption(self):
        for deco in ('@pytest.mark.skipif(not RUN.exists(), reason="private run directory not present")\n',
                     '@pytest.mark.skipif(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1", reason="private data")\n'):
            s = P + deco + 'def test_r():\n    K.Desk(RUN / "desk")\n'
            self.assertEqual(RI.scan_source(s)["other_lines"], [4], deco)

    def test_a_file_that_never_names_the_private_project_is_not_a_user(self):
        self.assertEqual(RI.scan_source('def test_x(tmp_path):\n    (tmp_path / "w") / "desk"\n')["other_lines"], [])


class Inventory(unittest.TestCase):
    def setUp(self):
        self.inv = RI.inventory(HERE, exclude=("test_v10_r0343_xn_hygiene.py", pathlib.Path(__file__).name))

    def test_no_test_file_reads_or_copies_real_records_by_default(self):
        self.assertEqual({f: s["other_lines"] for f, s in self.inv.items() if s["other_lines"]}, {})

    def test_the_opt_in_real_record_tests_may_only_shrink(self):
        now = {(f, t) for f, s in self.inv.items() for t in s["opt_in"]}
        self.assertEqual(sorted(now - KNOWN_OPT_IN), [], "a new real-record test: write a synthetic test instead (tests/ym_fx_*.py, v9.delta.practice)")

    def test_every_opt_in_test_names_its_synthetic_twin(self):
        import ast
        for f in self.inv:
            src = (HERE / f).read_text(encoding="utf-8")
            reasons = [ast.get_source_segment(src, n) for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and "REAL_RECORD_PROPERTY" in (ast.get_source_segment(src, n) or "")]
            self.assertTrue(reasons, f)
            for r in reasons:
                self.assertIn("twin", r.lower(), f)

    def test_fixture_helpers_never_name_the_private_project(self):
        for h in HELPERS:
            s = (HERE / h).read_text(encoding="utf-8")
            self.assertNotIn(RI.PROJECT_MARK, s, h)
            self.assertEqual(RI.DESK_USE.findall(s), [], h)


if __name__ == "__main__":
    unittest.main()
