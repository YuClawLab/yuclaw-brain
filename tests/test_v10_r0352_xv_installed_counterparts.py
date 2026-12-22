"""R03-52 xv (worker, Claude; developer evidence, not independent): INSTALLED-suite counterparts of checks whose original form needs the
source checkout (MASTER §3 "Extract product behaviour into installed tests with the minimum synthetic inputs").

Each test names the original id it stands in for. The original stays in the developer suite unchanged (tests/suite_manifest.py) and keeps
asserting the same rule against the REAL checkout; the counterpart asserts the same product rule against a SYNTHETIC tree built here, so it
runs wherever the product is importable (checkout or installed wheel). Expected outcomes come from the product's documented markers
(v9.delta.store.public_tree_root: release_manifest.json + pyproject.toml; v3.receipts.storage._in_public_tree: a docs/ folder beside
release_manifest.json), written here by hand, never copied from product output."""
import json
import pathlib

import pytest

from v3.receipts.contracts import ContractError
from v8.workbench import store as wb_store
from v9.delta import export, fixtures
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore


def _public_repo(tmp_path):
    """a fictional public repository: the two marker files only (no code, no checkout)."""
    pub = tmp_path / "public-repo"; (pub / "docs").mkdir(parents=True)
    (pub / "release_manifest.json").write_text("{}\n"); (pub / "pyproject.toml").write_text("[project]\nname = 'fictional'\n")
    return pub


# counterpart of tests.test_v8_workbench_store.TestStore::test_public_tree_refused
def test_v8_workspace_inside_a_public_docs_tree_is_refused_and_outside_is_accepted(tmp_path):
    pub = _public_repo(tmp_path)
    with pytest.raises(ContractError):
        wb_store.Workspace(pub / "docs" / "should-never-exist")
    assert not (pub / "docs" / "should-never-exist").exists()                     # refused before anything is created
    ok = wb_store.Workspace(tmp_path / "private" / "ws")                           # nearby valid case: outside the public tree
    assert ok.load()["events"] == []


# counterpart of tests.test_v9_delta_engine.Workflow::test_export_outside_public_tree_only
def test_v9_export_and_workspace_inside_a_public_repository_are_refused(tmp_path):
    pub = _public_repo(tmp_path)
    out = tmp_path / "out"; out.mkdir()
    fixtures.run(str(tmp_path / "ws"), str(out)); st = DeltaStore(tmp_path / "ws", create=False)
    with pytest.raises(DeltaRefusal, match="EXPORT_IN_PUBLIC_TREE"):
        export.build_packet(st, "prop:expansion", str(pub / "docs" / "x.zip"), op_id="t:export:public")
    assert not (pub / "docs" / "x.zip").exists()
    with pytest.raises(DeltaRefusal, match="EXPORT_PATH"):
        export.build_packet(st, "prop:expansion", str(out / ".." / "x.zip"), op_id="t:export:trav")
    with pytest.raises(DeltaRefusal, match="WORKSPACE_IN_PUBLIC_TREE"):
        DeltaStore(pub / "v9" / "delta" / "ws")
    DeltaStore(pub / "internal" / "ws")                                              # the documented exception: internal/ inside the tree
    res = export.build_packet(st, "prop:expansion", str(out / "ok.zip"), op_id="t:export:ok")   # nearby valid case: outside the tree
    assert (out / "ok.zip").is_file() and res
