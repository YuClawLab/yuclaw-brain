"""R03-52 xv XV-SIG-UNAVAILABLE-01: the supported offline installation (install.sh: wheel --no-deps + pins/runtime.lock) has no
`cryptography` wheel (the hash-locked wheelhouse holds none), so v8 SHD/PRC/module-packet and v9 brief signatures cannot run there.
Those features must refuse with the typed E_SIGNATURES_UNAVAILABLE and an honest message (the old text told the user to 'install
yuclaw with its declared dependencies', which the supported installation cannot do), and checking an existing signature must answer
UNVERIFIABLE rather than VALID or a traceback. Nearby valid case: where cryptography IS importable, signing and verifying still work."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import v8

PRODUCT_ROOT = pathlib.Path(v8.__file__).resolve().parents[1]
BLOCK = ("import sys, importlib.abc\n"
         "class B(importlib.abc.MetaPathFinder):\n"
         "    def find_spec(self, n, p, t=None):\n"
         "        if n.split('.')[0] == 'cryptography': raise ModuleNotFoundError(f\"No module named '{n}'\", name=n)\n"
         "sys.meta_path.insert(0, B())\n")
PROBE = ("from v8.workbench.modules import envelope as E\n"
         "from v8.workbench.modules.core import ModuleError\n"
         "pem = None\n"
         "try:\n    pem = E.generate()[0]; print('GENERATED')\n"
         "except ModuleError as e:\n    print('REFUSED', e.code, '|', e.detail)\n"
         "try:\n    s = E.sign('shd.approval', {'a': 1}, pem or b''); print('SIGNED', E.verify(s, 'shd.approval')['integrity'])\n"
         "except ModuleError as e:\n    print('REFUSED', e.code, '|', e.detail)\n"
         "env = {'envelope': E.ENVELOPE, 'record_type': 'shd.approval', 'body': {'a': 1}, 'signature': 'A' * 86 + '==',\n"
         "       'signer': {'algorithm': 'Ed25519', 'public_key': 'A' * 43 + '=', 'key_id': E.key_id(bytes(32))}}\n"
         "print('VERIFY', E.verify(env, 'shd.approval')['integrity'])\n")


def child(blocked):
    # R03-52 lead (after freeze F2): PREPEND the product root; replacing PYTHONPATH dropped the folder where the installed runner links the
    # host copies of the declared dependencies, so the child could not import cryptography although the skip check (inheriting the full
    # path) could (lead/installed_0b6829a6_hostdeclared). The product refusal itself was correct for that child.
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(x for x in (str(PRODUCT_ROOT), os.environ.get("PYTHONPATH", "")) if x))
    return subprocess.run([sys.executable, "-B", "-c", (BLOCK if blocked else "") + PROBE], capture_output=True, text=True, timeout=120,
                          env=env, cwd=tempfile.gettempdir())


class SignaturesUnavailable(unittest.TestCase):
    def test_signing_refuses_with_a_typed_honest_message_and_checking_answers_unverifiable(self):
        r = child(True); self.assertEqual(r.returncode, 0, r.stderr[-800:])
        lines = [l for l in r.stdout.splitlines() if l.startswith("REFUSED")]
        self.assertEqual(len(lines), 2, r.stdout)
        for l in lines:
            self.assertIn("E_SIGNATURES_UNAVAILABLE", l)
            self.assertIn("cannot be made or checked", l)
            self.assertIn("this installation does not include it", l)
            self.assertNotIn("install yuclaw with its declared dependencies", l)
            self.assertIn("Nothing was signed", l)
        self.assertIn("VERIFY UNVERIFIABLE", r.stdout)

    @unittest.skipUnless(subprocess.run([sys.executable, "-c", "import cryptography"], capture_output=True).returncode == 0,
                         "cryptography is not importable in this interpreter (the supported offline installation)")
    def test_with_cryptography_signing_is_not_refused(self):
        r = child(False); self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertNotIn("E_SIGNATURES_UNAVAILABLE", r.stdout); self.assertIn("GENERATED", r.stdout); self.assertIn("SIGNED VALID", r.stdout)
