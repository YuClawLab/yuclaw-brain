"""Test-session hygiene (R03-43 §03, worker xn). See tests/private_data_guard.py.

* No Python bytecode caches are written during a test run (nothing lands beside imported evidence or sealed modules).
* A test that reads or lists the real desk/research is skipped (PRIVATE_DATA_BLOCKED) unless YUCLAW_TESTS_PRIVATE_DATA=1;
  a test that copies it into a test tree is always skipped (PRIVATE_DATA_COPY_BLOCKED).
* A test that would write into the private project root, or link a test tree into it, fails (PRIVATE_ROOT_WRITE).
* A test that tries to reach a non-loopback address or resolve a non-loopback name fails (TEST_NETWORK_BLOCKED)."""
import sys

import pytest

sys.dont_write_bytecode = True

try:
    import private_data_guard as _pdg
except ImportError:                                                     # imported as tests.conftest with only the repo root on sys.path
    from tests import private_data_guard as _pdg


def _skip(msg):
    raise pytest.skip.Exception(msg + " (a test tree may not rely on real records: R03-43 §03; synthetic fixture pending)", allow_module_level=True)


def _fail(msg):
    raise pytest.fail.Exception(msg + " (R03-43 §03: tests never write into the private project root)", pytrace=False)


def _net(msg):
    raise pytest.fail.Exception(msg + " (R03-43 §15: tests are local; no outside host is contacted)", pytrace=False)


GUARD = _pdg.install(_skip, _fail)
NET_GUARD = _pdg.install_net(_net)


# ---------------------------------------------------------------------------------------------------------------- R03-52 xv: two suites
# MASTER §3: a DEVELOPER suite (the whole checkout: tools, historic scripts, build logic, public-site artefacts) and an INSTALLED suite
# (the supported product from an offline installation with synthetic fixtures). `--yuclaw-suite=installed` leaves out ONLY what
# tests/suite_manifest.py lists, each entry with the checkout material it needs; every left-out id still runs in the developer suite
# (`--yuclaw-suite=developer`, or the default `all`). The installed suite refuses to start when the product is imported from a source
# tree (a checkout shadowing the wheel), and the developer suite refuses to start without a checkout.
import pathlib as _pl

try:
    import suite_manifest as _sm
except ImportError:                                                     # imported as tests.conftest with only the repo root on sys.path
    from tests import suite_manifest as _sm

_LEFT_OUT = {"modules": [], "nodes": []}


def pytest_addoption(parser):
    parser.addoption("--yuclaw-suite", choices=("all", "developer", "installed"), default="all",
                     help="all/developer: every test of the checkout; installed: the supported product only (tests/suite_manifest.py lists what is left out and why)")


def _suite(config):
    return config.getoption("--yuclaw-suite", default="all")


def _product_tree():
    import v9
    f = _pl.Path(v9.__file__).resolve().parent.parent
    return f, ((f / "pyproject.toml").is_file() or (f / ".git").exists())


def pytest_report_header(config):
    try:
        where, src = _product_tree()
    except Exception as exc:                                            # noqa: BLE001
        return [f"yuclaw suite: {_suite(config)}; product NOT importable ({type(exc).__name__})"]
    return [f"yuclaw suite: {_suite(config)}; product imported from {'a SOURCE TREE' if src else 'an installed location'}: {where}"]


def pytest_sessionstart(session):
    s = _suite(session.config)
    if s == "all":
        return
    where, src = _product_tree()
    if s == "installed" and src:
        pytest.exit(f"CHECKOUT_SHADOWS_WHEEL: the installed suite imports v9 from the source tree {where}; run it from a workspace without the checkout", returncode=4)
    if s == "developer" and not (src and _sm.checkout_root() is not None):
        pytest.exit(f"NO_CHECKOUT: the developer suite needs the source checkout that holds tests/ (product imported from {where})", returncode=4)


def pytest_ignore_collect(collection_path, config):
    if _suite(config) != "installed":
        return None
    p = _pl.Path(str(collection_path))
    if p.suffix == ".py" and p.stem in _sm.DEVELOPER_ONLY_MODULES:
        _LEFT_OUT["modules"].append(p.stem)
        return True
    return None


def pytest_collection_modifyitems(config, items):
    if _suite(config) != "installed":
        return
    keep, out = [], []
    for it in items:
        # a developer-only MODULE named explicitly on the command line is collected anyway (pytest consults pytest_ignore_collect only
        # while walking a directory), so its items are deselected here too
        stem = it.nodeid.split("::", 1)[0].rsplit("/", 1)[-1][:-3]
        (out if it.nodeid in _sm.DEVELOPER_ONLY_NODES or stem in _sm.DEVELOPER_ONLY_MODULES else keep).append(it)
    if out:
        _LEFT_OUT["nodes"].extend(it.nodeid for it in out)
        config.hook.pytest_deselected(items=out)
        items[:] = keep


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    if _suite(config) != "installed":
        return
    terminalreporter.write_line(f"yuclaw installed suite: {len(set(_LEFT_OUT['modules']))} developer-only modules and {len(_LEFT_OUT['nodes'])} developer-only tests "
                                f"were left out (tests/suite_manifest.py names the checkout material each needs; they run in the developer suite)")
