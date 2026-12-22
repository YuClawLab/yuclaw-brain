"""Restricted-worker bootstrap for the macOS backend of the protected reader (R03-49 wm). Never imported by the server.

    <python> -I -S -B iso_mac_boot.py <policy.json>

Started by the trusted broker (iso_mac.confined) with an EMPTY environment, no inherited descriptors (close_fds) and its own
session. Standard library only. Before any untrusted byte is read it:
  1. checks the broker-written policy (schema, backend, absolute sandbox tool, program in the execute list, profile that denies by
     default and refuses network and new processes);
  2. closes every inherited descriptor above 2, moves to /, sets umask 077;
  3. sets the resource limits macOS enforces: CPU seconds, file size, open descriptors, no core files (memory: see iso_mac - the
     broker's footprint watchdog; RLIMIT_AS is not enforced by macOS and limiting it would break the shared library cache);
  4. execs /usr/bin/sandbox-exec -p <profile> <program...>: the sandbox tool applies the profile to itself, then execs the program
     (the worker interpreter or pdftotext) under it, with an empty environment. The profile cannot be lifted by the program."""
import json
import os
import resource
import sys

SCHEMA = "yuclaw.iso-policy/1"
BACKEND = "macos-seatbelt/1"
REQUIRED_PROFILE_LINES = ("(version 1)", "(deny default)", "(deny process-fork)", "(deny network*)")


def _fail(msg: str, code: int = 97):
    sys.stderr.write("[iso-mac-boot] " + msg + "\n"); sys.stderr.flush(); os._exit(code)


def load_policy(path: str) -> dict:
    with open(path, "rb") as f:
        raw = f.read(4 * 1024 * 1024)
    try:
        pol = json.loads(raw)
    except ValueError:
        _fail("policy rejected (not JSON)", 96)
    if not isinstance(pol, dict) or pol.get("schema") != SCHEMA or pol.get("backend") != BACKEND or pol.get("mode") not in ("python", "exec"):
        _fail("policy rejected", 96)
    for k in ("argv", "exec_files"):
        if not isinstance(pol.get(k), list) or not pol[k] or not all(isinstance(x, str) for x in pol[k]):
            _fail(f"policy field {k} rejected", 96)
    if not all(os.path.isabs(x) for x in pol["exec_files"]) or pol["argv"][0] not in pol["exec_files"]:
        _fail("the program to start is not in the policy's execute list", 96)
    tool = pol.get("sandbox_exec")
    if not isinstance(tool, str) or not os.path.isabs(tool) or not os.path.isfile(tool):
        _fail("the sandbox tool is missing", 95)
    prof = pol.get("profile")
    if not isinstance(prof, str) or "\0" in prof:
        _fail("policy profile rejected", 96)
    lines = {ln.strip() for ln in prof.splitlines()}
    if not all(r in lines for r in REQUIRED_PROFILE_LINES) or any(ln.startswith(("(allow network", "(allow process-fork", "(allow mach-lookup", "(allow system-socket")) for ln in lines):
        _fail("policy profile rejected (it must deny by default, deny network and process creation)", 96)
    lim = pol.get("rlimits")
    if not isinstance(lim, dict) or not all(isinstance(lim.get(k), int) and lim[k] >= 0 for k in ("cpu_seconds", "file_size", "open_files")):
        _fail("policy limits rejected", 96)
    return pol


def close_inherited():
    try:
        top = os.sysconf("SC_OPEN_MAX")
    except (ValueError, OSError):
        top = 4096
    os.closerange(3, max(4, min(int(top), 1 << 16)))


def apply_limits(lim: dict):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    for key, res in (("cpu_seconds", resource.RLIMIT_CPU), ("file_size", resource.RLIMIT_FSIZE), ("open_files", resource.RLIMIT_NOFILE)):
        v = int(lim[key]); resource.setrlimit(res, (v, v))


def main(argv) -> int:
    if len(argv) != 2:
        _fail("usage: iso_mac_boot.py <policy.json>", 96)
    os.chdir("/"); os.umask(0o077)
    pol = load_policy(argv[1])
    close_inherited()
    try:
        apply_limits(pol["rlimits"])
    except (ValueError, OSError) as exc:
        _fail(f"resource limits could not be set ({type(exc).__name__})")
    tool = pol["sandbox_exec"]
    os.execve(tool, [tool, "-p", pol["profile"]] + pol["argv"], {})
    return 98


if __name__ == "__main__":
    sys.exit(main(sys.argv))
