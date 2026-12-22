import io
from unittest.mock import patch
from openpyxl import load_workbook
import unittest
from tests import test_v10_whole_currency_flow as fixture
from v9.delta import wbfund as W, research as R, fplan as F

class LegacyExport(unittest.TestCase):
    setUp = fixture.F15WholeCurrency.setUp
    tearDown = fixture.F15WholeCurrency.tearDown
    def test_legacy_numeric_export_requires_fresh_export_before_any_edit(self):
        st=R.ResearchStore(self.d.root)
        plan=st.records("FUNDING_PLAN")[0]
        build=W.build_workbook
        def historical(*args,**kw):
            data,mapping,formulas,names=build(*args,**kw)
            wb=load_workbook(io.BytesIO(data))
            for row in mapping:
                if row['editable']:
                    sheet,cell=row['cell'].split('!');wb[sheet][cell].number_format='#,##0.00'
            out=io.BytesIO();wb.save(out);return out.getvalue(),mapping,formulas,names
        item=W._cells_for(F.plan_body(plan))[0]['item']
        with patch.object(W,'build_workbook',historical):
            ex=W.export(self.d,plan,project=self.f['project'],editable=[item])
        data=(W._folder(self.d)/ex['body']['file']).read_bytes();before=st.path.read_bytes()
        self.assertEqual(W.inspect(self.d,data,'old.xlsx',project=self.f['project'])['state'],'NO_EDIT')
        for value in (0.17,42):
            wb=load_workbook(io.BytesIO(data));sheet,cell=ex['body']['allowlist'][0]['cell'].split('!');wb[sheet][cell]=value;out=io.BytesIO();wb.save(out)
            ins=W.inspect(self.d,out.getvalue(),'old.xlsx',project=self.f['project'])
            self.assertEqual(ins['state'],'REFUSED')
            self.assertIn('WB_REEXPORT_REQUIRED',[x['code'] for x in ins['problems']])
        self.assertEqual(st.path.read_bytes(),before)
