import base64
import hashlib
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from v8.workbench.modules import envelope as e

def test_v2():
    secret,pub,kid=e.generate()
    roots={kid:{"public_key":pub,"revoked":False}}
    for typ in e.RECORD_TYPES:
        env=e.sign(typ,{"message":"synthetic"},secret)
        assert e.verify(env,typ,roots)["trust"]=="TRUSTED"
        assert e.verify(env,typ,{})["trust"]=="UNKNOWN_SIGNER"
        for patch in ({"envelope":"yuclaw.signed-record/1"},{"body":{}},{"signer":[]},{"signer":{"algorithm":"Ed25519"}},{"extra":None}):
            assert e.verify(dict(env,**patch),typ,roots)["integrity"]=="INVALID"
    roots[kid]["revoked"]=True
    assert e.verify(env,typ,roots)["trust"]=="REVOKED_ROOT"

def test_archival_only():
    k=Ed25519PrivateKey.generate()
    pk=k.public_key().public_bytes_raw()
    kid=hashlib.sha256(b"YUCLAW-ED25519-KEY/1\x00"+pk).hexdigest()[:32]
    pub=base64.b64encode(pk).decode()
    roots={kid:{"public_key":pub,"revoked":False}}
    sig=k.sign(b'YUCLAW-SIGNED-RECORD/1\x00shd.approval\x00{}')
    old=dict(envelope="yuclaw.signed-record/1",record_type="shd.approval",body={},
        signer=dict(algorithm="Ed25519",public_key=pub,key_id=kid),signature=base64.b64encode(sig).decode())
    assert e.verify(old,"shd.approval",roots)["integrity"]=="INVALID"
    sk,_,_=e.generate()
    receipt=e.countersign_legacy(old,"shd.approval",roots,sk)
    assert e.verify(receipt,"archive.attestation")["integrity"]=="VALID"
    assert e.verify(receipt,"shd.approval")["integrity"]=="INVALID"
    roots[kid]["revoked"]=True
    with pytest.raises(e.ModuleError):
        e.countersign_legacy(old,"shd.approval",roots,sk)
