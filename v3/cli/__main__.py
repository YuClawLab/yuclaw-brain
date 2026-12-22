"""Dispatch entry point so `yuclaw <cmd>` / `python3 -m v3.cli <cmd>` works.

Commands are imported LAZILY (only when invoked) so the CLI starts fast and a
single command's optional deps never block the others.
"""
from __future__ import annotations

import importlib
import sys

# name -> "module:attr" of a `main(argv) -> int` callable.
COMMANDS: dict[str, str] = {
    # v4 surface
    "why": "v4.api.why_cli:main",
    "memo": "v4.memo.cli:main",
    "cascade": "v4.api.cascade_cli:main",
    "share": "v4.share.cli:main",
    "keys": "v4.auth.cli:main",
    "demo": "v4.demo.cli:main",
    "verify": "v3.cli.verify:main",
    "workbench": "v8.workbench.cli:main_from_yuclaw",
    # v5.0: one-command Validation Lab reproduction (packaged mirror of
    # tools/replay_lab.py — the standalone stdlib script keeps working as-is)
    "replay-lab": "v3.lab.replay_check:main",
    # usefulness build (2026-07-16): derived-data exports + lens summaries
    "events": "v3.cli.events:main",
    "research-export": "v3.cli.research_export:main",
    # 5.2: Signal Review client-side pre-check (local-only, never transmits)
    "intake-check": "v3.cli.intake_check:main",
    # 5.3: Evidence Passport — deterministic claim check
    "check-claim": "v3.cli.check_claim:main",
    # v7: check → reproduce → challenge → document use (shared v3.receipts logic)
    "packet": "v3.cli.packet:main",
    "receipts": "v3.cli.receipts:main",
    "evidencebench": "v3.cli.evidencebench:main",
    "challenge": "v3.cli.challenge:main",
    "decision": "v3.cli.decision:main",
    "lens": "v3.cli.lens:main",
    "export": "v3.cli.export:main",
    # legacy v3 helpers (kept available; not part of the documented v4 surface)
    "replay": "v3.cli.replay:main",
    "validation": "v3.cli.validation:main",
    "profile": "v3.cli.profile:main",
    "watch": "v3.cli.watch:main",
    "brief": "v3.cli.brief:main",
}


# One-line descriptions for `yuclaw --help` (ORDER 2026-09-05B D1). Every
# command in COMMANDS has one; the help gate in the abuse matrix asserts it.
DESCRIPTIONS: dict[str, str] = {
    "why": "composite classification + ranked evidence with SEC source URLs for one ticker",
    "memo": "evidence memo for a ticker — grounded, citation-verified, language-linted",
    "cascade": "supply-chain cascade view for a ticker (deterministic, evidence-backed)",
    "share": "share a research view (derived data only)",
    "keys": "manage API keys for the REST server",
    "demo": "3-minute guided offline journey — zero config, no backend",
    "verify": "Verified Research Ledger integrity check for a ticker/date",
    "workbench": "v8/v9 LOCAL workbench: source → typed claim → export, with the SHD/EVO/COM/PRC modules (try: yuclaw workbench guide · selftest · serve --workspace DIR)",
    "replay-lab": "reproduce the Validation Lab from the public bundle (exit 0 = internal reproduction; external provenance is separate)",
    "events": "accepted-events export (derived data only)",
    "research-export": "offline point-in-time CSV/JSON export from complete, manifest-matched public history",
    "intake-check": "client-side pre-check of a signal CSV for Signal Review (never transmits)",
    "check-claim": "Evidence Passport — deterministic claim check (--text, --ticker/--type/--date-range, --accession)",
    "packet": "offline verification packet — build from public artifacts, or verify exact bytes + replay the frozen bundle (v7)",
    "receipts": "local receipt workflow — import / observe bytes / review (authorized) / derive / counts / export / scoreboard (v7)",
    "evidencebench": "score EvidenceBench predictions against a supplied item set (--items; rubric v1 exact, v2 candidate; stdlib-only) (7.0.1)",
    "challenge": "structured challenge bound to an exact artifact + claim id; dispositions keep the original finding (v7)",
    "decision": "document-use receipt bound to an exact packet manifest digest; export needs permission (v7)",
    "lens": "lens summary-card data as JSON (the numbers the page renders)",
    "export": "lens events export (--format csv|json; --page builds the evidence packet)",
    "replay": "point-in-time classification for a ticker at end of a date",
    "validation": "in-sample event validation + forward tracking ledger (text)",
    "profile": "ticker profile (legacy v3 helper)",
    "watch": "watch a ticker for new evidence (legacy v3 helper)",
    "brief": "evidence brief (legacy v3 helper)",
}
EXIT_CODES = ("Exit codes: 0 = success · 1 = operation ran, negative result "
              "(e.g. verify mismatch, replay-lab mismatch) · "
              "2 = usage/validation error · 3 = environment unsupported · 4 = required external verification incomplete")


def help_text() -> str:
    width = max(len(c) for c in COMMANDS)
    lines = [f"yuclaw {_version()} — evidence-first financial research CLI "
             f"(research and education only; not investment advice)",
             "", "usage: yuclaw <command> [args]   ·   yuclaw <command> --help", "", "commands:"]
    for name in sorted(COMMANDS):
        lines.append(f"  {name.ljust(width)}  {DESCRIPTIONS.get(name, '')}")
    lines += ["", EXIT_CODES]
    return "\n".join(lines)


def _resolve(spec: str):
    mod, attr = spec.split(":")
    return getattr(importlib.import_module(mod), attr)


def _version() -> str:
    try:
        from importlib.metadata import version
        return version("yuclaw")
    except Exception:
        return "unknown (not installed as a distribution)"


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] in ("--version", "version", "-V"):
        print(f"yuclaw {_version()}")
        return 0
    if argv and argv[0] in ("--help", "-h", "help"):
        print(help_text())
        return 0
    if not argv:
        print(f"usage: yuclaw <command> [args]   (yuclaw --help lists the commands)\n"
              f"commands: {', '.join(sorted(COMMANDS))}\n{EXIT_CODES}",
              file=sys.stderr)
        return 2
    cmd, *rest = argv
    if cmd not in COMMANDS:
        print(f"unknown command: {cmd!r}\ncommands: {', '.join(sorted(COMMANDS))}\n"
              f"(yuclaw --help lists them with one-line descriptions)", file=sys.stderr)
        return 2
    try:
        return _resolve(COMMANDS[cmd])(rest)
    except ModuleNotFoundError as exc:                                  # R03-52 xv (XV-CLI-DEPS-01)
        top = (exc.name or "").split(".")[0]
        if top not in OPTIONAL_THIRD_PARTY:
            raise                                                       # an internal error is never swallowed
        print(_missing_package_text(cmd, top), file=sys.stderr)
        return 3


# R03-52 xv (XV-CLI-DEPS-01): the supported workbench installation (install.sh: the wheel with --no-deps + pins/runtime.lock) carries
# only what `python -m v9.delta` needs. These importable names belong to the third-party packages the distribution metadata lists
# (core + extras); a command that needs one of them, when it is absent, ends with exit 3 ("environment unsupported") and a plain
# message instead of a traceback. Any other missing module is a defect and still raises.
OPTIONAL_THIRD_PARTY = frozenset({"click", "cryptography", "feedparser", "httpx", "jinja2", "pandas", "psycopg2", "pydantic", "requests",
                                  "tenacity", "fastapi", "uvicorn", "mcp", "langchain_core", "llama_index"})


def _missing_package_text(cmd: str, package: str) -> str:
    return (f"yuclaw {cmd}: this command needs the Python package '{package}', which this installation does not include. "
            f"The supported workbench runs with: python -m v9.delta (see the guide). Nothing was changed.\n"
            f"yuclaw {cmd}\u00a0: cette commande a besoin du paquet Python «\u00a0{package}\u00a0», que cette installation ne contient pas. "
            f"L’atelier pris en charge se lance avec\u00a0: python -m v9.delta (voir le guide). Rien n’a été modifié.")


if __name__ == "__main__":
    sys.exit(main())
