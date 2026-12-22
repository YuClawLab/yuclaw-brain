"""R03-52 xv: where a test finds what it reads (MASTER §3 "Restore coverage").

PRODUCT resources (files that ship in the wheel: v3/, v4/, v8/workbench/, v9/ and their resources) are located through the IMPORTED
package, so the developer suite reads the checkout copy and the installed suite reads the installed copy - the one a customer gets.
CHECKOUT material (docs/, tools/, cron/, output/, schemas/, pyproject.toml, the public site) exists only in a source checkout; tests that
need it are listed in tests/suite_manifest.py and run in the developer suite only."""
import importlib
import pathlib

TESTS = pathlib.Path(__file__).resolve().parent


def package_dir(dotted: str) -> pathlib.Path:
    """the folder of an imported package or module's package (e.g. 'v8.workbench' -> .../v8/workbench)."""
    m = importlib.import_module(dotted)
    f = pathlib.Path(m.__file__).resolve()
    return f.parent


def package_file(dotted_module: str) -> pathlib.Path:
    """the source file of an imported module (e.g. 'v3.u350.market_calendar' -> .../v3/u350/market_calendar.py)."""
    return pathlib.Path(importlib.import_module(dotted_module).__file__).resolve()


def checkout_root():
    """the source checkout holding this tests/ folder, or None in an installed-only workspace."""
    r = TESTS.parent
    return r if (r / "pyproject.toml").is_file() and (r / "v9" / "__init__.py").is_file() else None


class checkout_tool:
    """A CHECKOUT tool module (tools/<name>.py) imported on first use, not at test-module import. Only the tests listed as developer-only
    in tests/suite_manifest.py touch it, so the product tests of the same module still collect and run in the installed suite. A missing
    tool raises ModuleNotFoundError at the point of use (never hidden)."""

    def __init__(self, name):
        object.__setattr__(self, "_xv_name", name)

    def _xv_mod(self):
        return importlib.import_module(object.__getattribute__(self, "_xv_name"))

    def __getattribute__(self, a):
        return getattr(object.__getattribute__(self, "_xv_mod")(), a)

    def __setattr__(self, a, v):
        setattr(object.__getattribute__(self, "_xv_mod")(), a, v)

    def __delattr__(self, a):
        delattr(object.__getattribute__(self, "_xv_mod")(), a)
