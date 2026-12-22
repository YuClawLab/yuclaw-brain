"""Regression for the native Mac browser/Excel reproduction, fictional only."""
import copy
import io
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock
from v9.delta import practice as PR, desk as K, research as R, fplan as F, citectx as CX, wbfund as WB
from v9.delta.contracts import DeltaRefusal


def changed(raw, cell, value):
    cell = cell.rsplit('!', 1)[-1]
    source = zipfile.ZipFile(io.BytesIO(raw)); out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for n in source.namelist():
            data = source.read(n)
            if n == 'xl/worksheets/sheet1.xml':
                root = ET.fromstring(data)
                target = next(c for c in root.iter() if c.tag.endswith('}c') and c.get('r') == cell)
                target.find('{*}v').text = value
                data = ET.tostring(root)
            z.writestr(n, data)
    return out.getvalue()


class CitedAmountBoundary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        init = PR.init(Path(self.tmp.name)/'fictional', f15_whole_units=True)
        self.d = K.Desk(init['desk']); self.fx = PR.seed_f15(self.d, init['root'], whole_units=True)
        self.st = R.ResearchStore(self.d.root); self.rec = self.st.get(self.fx['P1'], 1)
        self.plan = copy.deepcopy(self.rec['body']); self.pid = self.fx['project']
        self.store = self.d.root/'review/research.jsonl'

    def assert_conflict(self, p, reason):
        states = CX.plan_context_states(self.d, p)
        self.assertIn(reason, [x.get('reason') for x in states])
        self.assertEqual(F.run(p, context_states=states)['claim']['state'], 'NOT_SHOWN')

    def test_unchanged_cited_amount_stays_supported(self):
        states = CX.plan_context_states(self.d, self.plan)
        self.assertFalse([x for x in states if x['state'] == 'CONFLICT'])
        self.assertEqual(F.run(self.plan, context_states=states)['scenarios'][0]['outcomes']['end_cash'], '0')

    def test_cited_obligation_export_refused_without_write(self):
        before = self.store.read_bytes()
        with self.assertRaises(DeltaRefusal) as e:
            WB.export(self.d, self.rec, project=self.pid, editable=['DUE'])
        self.assertEqual(e.exception.code, 'WB_SOURCED_NOT_EDITABLE')
        self.assertEqual(before, self.store.read_bytes())

    def test_old_export_edit_refused_and_save_cannot_consume(self):
        # Reproduce an export created by the vulnerable runtime, not a new policy.
        with mock.patch.object(F, 'cited_amount_bindings', return_value=[], create=True):
            ex = WB.export(self.d, self.rec, project=self.pid, editable=['DUE'])
        raw = (WB._folder(self.d)/ex['body']['file']).read_bytes()
        raw = changed(raw, ex['body']['allowlist'][0]['cell'], '28')
        before = self.store.read_bytes()
        result = WB.inspect(self.d, raw, 'old_export_changed.xlsx', project=self.pid)
        self.assertEqual(result['state'], 'REFUSED')
        self.assertIn('WB_SOURCED_NOT_EDITABLE', [x['code'] for x in result['refusals']])
        with self.assertRaises(DeltaRefusal):
            WB.save(self.d, result, 'old-preview-token', project=self.pid, data=raw)
        # Even a PREVIEW object from the old runtime must be re-inspected.
        with self.assertRaises(DeltaRefusal):
            WB.save(self.d, dict(result, state='PREVIEW'), 'old-preview-token', project=self.pid, data=raw)
        self.assertEqual(before, self.store.read_bytes())

    def test_old_noedit_return_does_not_create_draft(self):
        with mock.patch.object(F, 'cited_amount_bindings', return_value=[], create=True):
            ex = WB.export(self.d, self.rec, project=self.pid, editable=['DUE'])
        raw = (WB._folder(self.d)/ex['body']['file']).read_bytes(); before = self.store.read_bytes()
        self.assertEqual(WB.inspect(self.d, raw, 'noedit.xlsx', project=self.pid)['state'], 'NO_EDIT')
        self.assertEqual(before, self.store.read_bytes())

    def test_supporting_context_does_not_lock_an_assumption(self):
        rec = self.st.get(self.fx['P2'], 1)
        ex = WB.export(self.d, rec, project=self.pid, editable=['ops'])
        raw = (WB._folder(self.d)/ex['body']['file']).read_bytes()
        result = WB.inspect(self.d, changed(raw, 'E2', '42'), 'assumption.xlsx', project=self.pid)
        self.assertEqual(result['state'], 'PREVIEW')
        self.assertEqual(result['result']['new']['end_cash'], '8')

    def test_saved_mismatched_obligation_is_conflict(self):
        self.plan['obligations'][0]['amount'] = '28'
        self.assert_conflict(self.plan, 'AMOUNT_SOURCE_VALUE_MISMATCH')

    def test_source_reference_mismatch_is_conflict(self):
        self.plan['obligations'][0]['ref']['id'] = self.fx['C2']
        self.assert_conflict(self.plan, 'AMOUNT_SOURCE_REFERENCE_MISMATCH')

    def test_scale_mismatch_is_not_converted(self):
        self.plan['money_unit'] = 'USD millions'
        self.assert_conflict(self.plan, 'AMOUNT_SOURCE_UNIT_MISMATCH')

    def test_missing_reference_is_unresolved(self):
        self.plan['obligations'][0]['ref']['id'] = 'CC-999'
        self.assert_conflict(self.plan, 'AMOUNT_SOURCE_UNRESOLVED')

    def test_pool_and_receipt_bindings_are_protected(self):
        template = self.plan['obligations'][0]
        for collection in ('pool', 'receipt'):
            with self.subTest(collection=collection):
                p = copy.deepcopy(self.plan); p['obligations'] = []
                item = dict(template, amount='30')
                if collection == 'pool':
                    item.update(key='ops', permitted_uses='ANY'); item.pop('id')
                    p['opening']['pools'] = [item]; editable = 'ops'
                else:
                    item.update(id='IN', pool='ops', permitted_uses='ANY', timing='CONFIRMED')
                    p['receipts'] = [item]; editable = 'IN'
                rec = F.save(self.d, p, F.preview(p)['token'], project=self.pid)
                with self.assertRaises(DeltaRefusal) as e:
                    WB.export(self.d, rec, project=self.pid, editable=[editable])
                self.assertEqual(e.exception.code, 'WB_SOURCED_NOT_EDITABLE')

    def test_v3_action_value_is_checked_against_its_source(self):
        p = copy.deepcopy(self.plan); p['semantics'] = F.SEMANTICS_V3
        p['facilities'] = [F._fac(capacity='100')]
        action = F._draw('DRAW', 2, '28'); ref = dict(p['obligations'][0]['ref'], target='gross', recorded_state='SUPPORTED')
        action['amount_sources'] = [ref]; p['actions'] = [action]
        self.assert_conflict(p, 'AMOUNT_SOURCE_VALUE_MISMATCH')


if __name__ == '__main__':
    unittest.main()
