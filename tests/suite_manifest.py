"""R03-52 xv: what the INSTALLED suite leaves out, and why (MASTER §3: two explicit suites; no narrower suite may silently replace the old
denominator). Read by tests/conftest.py (`--yuclaw-suite=installed`) and by tools/r0352/installed_r0352.py `reconcile`.

Every entry names the CHECKOUT material it needs. Nothing here is skipped or excused: each listed module / test runs in the developer suite
(the default `all`, or `--yuclaw-suite=developer`) against the checkout, and its R03-51 installed observation is kept in the reconciliation
with its old-to-new mapping. Product behaviour that such a test also covers has an installed counterpart where one is named (REPLACED_BY)."""
try:
    from xv_paths import checkout_root  # noqa: F401  (re-exported for tests/conftest.py)
except ImportError:                                                     # imported as tests.suite_manifest
    from tests.xv_paths import checkout_root  # noqa: F401

# module stem -> the checkout material it needs (import-time or throughout)
DEVELOPER_ONLY_MODULES = {
    # the 21 R03-51 installed collection errors: each imports or reads checkout material at import time
    "test_capacity_assessment": "tools/yuclaw_capacity_assessment.py (checkout tool)",
    "test_cli_transcript_exact": "tools/cli_transcript.py (release transcript tool)",
    "test_deploy_verify": "tools/deploy_verify.py (live-site deploy verifier)",
    "test_evidencebench_page": "docs/ public site pages + repository history of docs/evidencebench",
    "test_refresh_staging_fresh_checkout": "cron/refresh_v3_pages.sh + git fresh clone of the repository",
    "test_release_manifest_titles": "tools/check_release_manifest.py + site pages",
    "test_release_notes_v8": "tools/ release-notes composer + policy records in the repository",
    "test_release_notes_v9": "tools/ release-notes composer + v9/policy records (excluded from the wheel)",
    "test_release_state_gate15": "tools/yuclaw_release_state_v6.py (release-state generator)",
    "test_release_state_gate5_append_only": "tools/yuclaw_release_state_v6.py (release-state generator)",
    "test_site_static_surfaces": "docs/ public site + README.md",
    "test_v10_mutation_harness": "tools/mutation_check.py + git (mutation harness of the checkout)",
    "test_v8_preflight_db_routing": "tools/yuclaw_disposable_pg.py + tools/yuclaw_release_state_v6.py",
    "test_v8_transcript_snapshot_mode": "tools/cli_transcript.py + README transcript of the checkout",
    "test_v8_u350_isolation_probe": "tools/yuclaw_disposable_pg.py + tools/check_u350_isolation.py",
    "test_v8_workbench_packaging": "pyproject.toml build configuration + tools/yuclaw_v8_clean_install.py (packaging of the checkout)",
    "test_v9_brief_packaging": "pyproject.toml build configuration + tools/yuclaw_v8_clean_install.py (packaging of the checkout)",
    # R03-51 installed errors / pass->skip whose subject is a checkout artefact
    "test_explorer_accessibility": "docs/explorer.html (the public site page under test)",
    "test_v10_r0352_xp_mac_folder": "tools/r0352/mac_folder_r0352.py + mac_import_r0352.py (Mac handoff kit tooling of the checkout; not in the wheel)",
    "test_v10_r0350_wb_fx_handoff": "SOURCE_CHECKOUT mode by design (--source-checkout <the checkout>); REPLACED_BY tests/test_v10_r0351_xv_fx_installed.py (INSTALLED mode, one-to-one assertions)",
}

# node id -> the checkout material it needs; REPLACED_BY names the installed counterpart where the product rule is testable without it
DEVELOPER_ONLY_NODES = {
    "tests/test_calendar_and_neff_guards.py::NeffGuard::test_stored_first_read_keeps_neff_pending": "output/oie/layered_dependency_first_read.json (stored research output in the checkout)",
    "tests/test_calendar_and_neff_guards.py::NeffGuard::test_tool_constant_matches_and_no_numeric_neff_path_without_S": "tools/yuclaw_layered_dependency.py",
    "tests/test_v8_workbench_store.py::TestStore::test_public_tree_refused": "the checkout's own docs/ as the public tree; REPLACED_BY tests/test_v10_r0352_xv_installed_counterparts.py::test_v8_workspace_inside_a_public_docs_tree_is_refused_and_outside_is_accepted",
    "tests/test_v9_delta_engine.py::Workflow::test_export_outside_public_tree_only": "the checkout itself as the public repository; REPLACED_BY tests/test_v10_r0352_xv_installed_counterparts.py::test_v9_export_and_workspace_inside_a_public_repository_are_refused",
    "tests/test_v10_r0344_ya_page.py::BuildIdentity::test_bid03_source_checkout_without_package": "a source checkout with NO installed distribution (the installed case is BID01 in the same class)",
    "tests/test_v8_mod_verification_016.py::Sensitivity::test_X11_each_disabled_control_is_caught_by_its_test_and_none_reaches_the_candidate": "copies and mutates the checkout's v3/ v8/ sources and tests (mutation sensitivity of the source tree)",
    "tests/test_receipts_engine.py::Counting::test_legacy_adapter_prefix_only": "docs/replication/replication_log.json (public research tree)",
    "tests/test_receipts_journeys.py::Reproduce::test_build_verify_tamper_and_first_discrepancy": "packet build --source <checkout with public artifacts>",
    "tests/test_receipts_journeys.py::ScoreboardAndParity::test_public_loader_refuses_synthetic_board_and_surfaces_share_it": "v3/api/server.py + docs/receipts/scoreboard.json of the checkout",
    "tests/test_receipts_boundaries_v1.py::ExitCodeContract::test_packet_exit_codes": "packet build --source <checkout with public artifacts>",
    "tests/test_receipts_interfaces.py::Interfaces::test_mcp_tool_reads_shared_loader": "docs/receipts/scoreboard.json of the checkout (+ the mcp extra)",
    "tests/test_receipts_interfaces.py::Interfaces::test_rest_route_reads_shared_loader": "docs/receipts/scoreboard.json of the checkout (+ the api extra)",
    "tests/test_receipts_v3_repairs.py::PacketBoundary::test_shipped_cli_rejections_and_real_frozen_bundle_replay": "packet build --source <checkout> + the frozen public bundle",
    "tests/test_receipts_v3_repairs.py::SurfacesAndCli::test_board_validation_absent_invalid_synthetic": "docs/receipts tree + pyproject.toml of the checkout",
    "tests/test_receipts_v3_repairs.py::SurfacesAndCli::test_rest_and_mcp_report_unavailable_not_zero_for_invalid_file": "docs/receipts/scoreboard.json of the checkout",
    "tests/test_receipts_v4_closure.py::PinnedContainment::test_valid_frozen_packet_replay_still_works": "packet build --source <checkout> + the frozen public bundle",
    "tests/test_receipts_v4_closure.py::PublicSchemaBoundary::test_served_object_is_constructed_and_surfaces_agree": "docs/receipts tree of the checkout",
    "tests/test_receipts_v5.py::OneConsistentView::test_T2_byte_equal_payloads_across_surfaces_and_html": "docs/receipts tree of the checkout",
    "tests/test_receipts_v5.py::PublicBoundary::test_errors_never_echo_inputs": "docs/receipts/scoreboard.json of the checkout",
    "tests/test_receipts_v5.py::PublicBoundary::test_nested_shapes_read_back_and_populated": "docs/receipts tree of the checkout",
    "tests/test_receipts_v5.py::SafeReads::test_frozen_packet_still_verifies": "packet build --source <checkout> + the frozen public bundle",
    "tests/test_lab_prose_derived.py::DerivedProse::test_the_generator_renders_prose_and_table_from_one_dictionary": "docs/replay/lab_replay_bundle.json + pyproject.toml (public Validation Lab page)",
    "tests/test_lab_prose_derived.py::DerivedProse::test_the_staged_page_in_this_tree_agrees_with_the_bundle_published_beside_it": "docs/ staged Validation Lab page + bundle",
    "tests/test_contribution_anatomy.py::Anatomy::test_command_and_published_example_without_weights": "tools/yuclaw_contribution_anatomy.py + docs/why/AAPL.json",
    "tests/test_ladder_full_validation.py::Ladder::test_cli_readiness_report_on_fixture": "tools/yuclaw_ladder_readiness.py",
    "tests/test_v8_readme_pypi.py::TestReadmePypi::test_check_passes_and_pyproject_points_at_it": "README.md / README_PYPI.md / pyproject.toml + tools/ of the checkout",
    "tests/test_research_audit_fixes.py::test_a_live_v2_bundle_is_refused_when_any_identity_field_is_dropped": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_audited_controls_refused[all_roots]": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_audited_controls_refused[false_evaluable]": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_audited_controls_refused[nw_p]": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_audited_controls_refused[one_root]": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_audited_controls_refused[score_binding]": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_current_routes_keep_historical_guides_separate": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_equivalent_cutoff_timezones_select_identical_rows": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_export_rejects_manifest_bound_preview": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_external_pin_is_required_and_wrong_pin_is_rejected": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_history_export_uses_complete_source_and_cutoff": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_new_replay_schema_cannot_silently_omit_identity_fields": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_original_reproduces_but_does_not_establish_external_provenance": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_responsive_tables_preserve_canonical_text_and_are_idempotent": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_standalone_verifier_is_identical": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_research_audit_fixes.py::test_viewport_must_measure_the_requested_file_not_a_404": "public research tree of the checkout (docs/replay, docs/why, docs/ site pages) and tools/replay_lab.py / tools/check_viewport.py (9.0.1 research-audit artefacts)",
    "tests/test_nightly_status.py::Adapter::test_real_launcher_exit_table_covers_known_gates": "cron/refresh_v3_pages.sh",
    # R03-52 xv follow-up: these four modules were whole-module developer-only; their PRODUCT tests (synthetic inputs) now run in the
    # installed suite under their ORIGINAL ids, and only the nodes below (checkout tools / site data / release records) stay here.
    "tests/test_gate15_study.py::Evaluator::test_cli_evaluate_and_gate_evidence": "tools/yuclaw_gate15_study.py CLI + build-packet --source <the checkout>",
    "tests/test_ladder_readiness_and_etf_class.py::Ladder::test_no_rung_is_promotable_without_window_decision_and_phase_c": "tools/yuclaw_ladder_readiness.py (checkout tool)",
    "tests/test_ladder_readiness_and_etf_class.py::Ladder::test_boundary_promotion_requires_every_dimension": "tools/yuclaw_ladder_readiness.py (checkout tool)",
    "tests/test_public_qa_20260915.py::CoverageConsistency::test_defect_fails_and_corrected_render_passes": "tools/check_coverage_consistency.py (site checker)",
    "tests/test_public_qa_20260915.py::BenchRubrics::test_cli_reads_the_supplied_items_and_enforces_identity": "docs/evidencebench items + meta of the public site",
    "tests/test_public_qa_20260915.py::SiteCorrections::test_table_wrapper_and_placeholder_and_claims": "tools/check_language.py (site language checker)",
    "tests/test_public_qa_20260915.py::HistoryContract::test_missing_page_and_mismatched_build": "tools/check_history_completeness.py (site checker)",
    "tests/test_public_qa_20260915.py::SiteCorrections::test_freshness_formatter_is_per_artifact": "tools/check_site_walk.py + tools/check_header_layout.py; REPLACED_BY tests/test_v10_r0352_xv_calendar_without_psycopg2.py::CalendarWithoutPsycopg2::test_calendar_imports_and_the_freshness_tag_is_computed (the three product assertions, without psycopg2)",
    "tests/test_v10_r0352_xv_freshness_status.py::SiteCheckers::test_the_site_checkers_recognise_the_unavailable_stamp_as_the_one_strip": "tools/check_site_walk.py + tools/check_header_layout.py (site checkers)",
    "tests/test_v10_r0352_xs_identity.py::GitArchiveWritesTheSource::test_git_archive_substitutes_commit_and_tree": "the git checkout (git archive export-subst of v9/delta/resources/BUILD_SOURCE.txt)",
    "tests/test_v5_closure.py::LegacyLogSource::test_absent_legacy_log_is_reported_not_zeroed_silently": "docs/replication/replication_log.json (public site record)",
    "tests/test_v5_closure.py::MinimumPython::test_no_312_only_fstring_grammar": "tools/check_py_minimum.py over the checkout",
    "tests/test_v5_closure.py::NotesV7::test_compose_and_correspondence": "docs/receipts/scoreboard.json + repository release policy",
}
