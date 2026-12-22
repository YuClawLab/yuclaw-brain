"""R03-52 xv: the installed-suite manifest (tests/suite_manifest.py) may only name tests that exist, each with the checkout material it
needs; an entry for a vanished test would silently shrink the denominator. Runs in both suites (tests/ travels with the installed run)."""
import pathlib
import subprocess
import sys

import suite_manifest as SM

TESTS = pathlib.Path(__file__).resolve().parent


def test_every_listed_module_exists_and_has_a_reason():
    for stem, why in SM.DEVELOPER_ONLY_MODULES.items():
        assert (TESTS / f"{stem}.py").is_file(), stem
        assert why.strip(), stem


def test_every_listed_node_is_a_real_test_in_a_module_that_is_not_already_left_out():
    for node, why in SM.DEVELOPER_ONLY_NODES.items():
        f, _, rest = node.partition("::")
        p = TESTS.parent / f
        assert p.is_file() and rest and why.strip(), node
        assert p.stem not in SM.DEVELOPER_ONLY_MODULES, node
        name = rest.split("::")[-1].split("[")[0]
        assert f"def {name}(" in p.read_text(), node
