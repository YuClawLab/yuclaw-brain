"""Focused v10 delivery regressions: actual intake routes and portable status.
Only fictional desks and owned canaries. No real workbook or external network.
"""
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import threading
import unittest
import urllib.parse
import zipfile
from unittest.mock import patch
from openpyxl import load_workbook
from v9.delta import wbfund as WB, workbook_view as WV, web, ppackage as PP, rproject as P
from v9.delta.contracts import DeltaRefusal
from tests import test_v10_r0319_source_integrity as fixture

class Delivery(unittest.TestCase):
    setUp = fixture.Integrity.setUp
    tearDown = fixture.Integrity.tearDown
    form = fixture.Integrity.form

    def workbook(self):
        ex = WB.export(self.d, self.pq, project=self.pid, editable=['ops'], lang='en')
        raw = (WB._folder(self.d)/ex['body']['file']).read_bytes()
        inbox = WV.folders(self.d)[0]; inbox.mkdir(parents=True, exist_ok=True)
        (inbox/'ok.xlsx').write_bytes(raw)
        return inbox, raw

    def server(self):
        s = web.DeltaServer(str(self.d.root.parent/'research/ledger'),str(self.d.root.parent/'out'),port=0,desk_dir=str(self.d.root))
        t = threading.Thread(target=s.serve_forever,daemon=True); t.start()
        self.addCleanup(lambda: (s.shutdown(),s.server_close(),t.join(5)))
        return s

    def request(self,s,lang,name,post=False,token='x'):
        values={'pid':self.pid,'wf':name,'lang':lang,'csrf':s.csrf,'preview_id':token}
        c=http.client.HTTPConnection('127.0.0.1',s.server_address[1],timeout=10)
        encoded=urllib.parse.urlencode(values)
        c.request('POST' if post else 'GET','/project/wbfund/save?lang='+lang if post else '/project/wbfund?'+encoded,
                  body=encoded if post else None,headers={'Host':'127.0.0.1','Content-Type':'application/x-www-form-urlencoded'})
        r=c.getresponse(); result=(r.status,r.read().decode());c.close();return result

    def test_http_external_symlink_refused_in_both_languages_and_methods(self):
        inbox,raw=self.workbook();out=Path(self.tmp.name)/'outside.xlsx';out.write_bytes(raw);(inbox/'link.xlsx').symlink_to(out)
        server=self.server(); store=self.d.root/'review/research.jsonl';before=store.read_bytes()
        for lang in ['en','fr']:
            for post in [False,True]:
                with self.subTest(lang=lang,post=post):
                    status,page=self.request(server,lang,'link.xlsx',post)
                    self.assertIn(status,[200,409]);self.assertIn('data-wb-state="REFUSED"',page);self.assertIn('WB_INVALID',page)
                    self.assertEqual(before,store.read_bytes())

    def test_missing_unreadable_oversize_directory_fifo_and_bad_names(self):
        inbox,raw=self.workbook();(inbox/'dir.xlsx').mkdir();(inbox/'big.xlsx').write_bytes(b'x'*(WB.LIMITS['compressed_bytes']+1))
        (inbox/'blocked.xlsx').write_bytes(raw);(inbox/'blocked.xlsx').chmod(0)
        self.addCleanup(lambda:(inbox/'blocked.xlsx').chmod(0o600) if (inbox/'blocked.xlsx').exists() else None)
        os.mkfifo(inbox/'pipe.xlsx');(inbox/'dangling.xlsx').symlink_to(inbox/'missing.xlsx')
        s=self.server()
        for name in ['missing.xlsx','blocked.xlsx','big.xlsx','dir.xlsx','pipe.xlsx','dangling.xlsx','../outside.xlsx','sub/ok.xlsx']:
            with self.subTest(name=name):
                status,page=self.request(s,'en',name)
                self.assertEqual(status,200);self.assertIn('data-wb-state="REFUSED"',page)

    def test_directory_symlink_is_refused(self):
        inbox,raw=self.workbook();other=inbox.with_name('moved');inbox.rename(other);inbox.symlink_to(other,target_is_directory=True)
        with self.assertRaises(DeltaRefusal):WV.read_inbox(self.d,'ok.xlsx',max_bytes=WB.LIMITS['compressed_bytes'])

    def test_replacement_during_open_does_not_read_canary(self):
        inbox,raw=self.workbook();other=Path(self.tmp.name)/'outside.xlsx';other.write_bytes(raw);real_open=os.open;read_calls=[];real_read=os.read
        def opening(path,flags,*a,**kw):
            if path=='ok.xlsx':
                (inbox/'ok.xlsx').unlink();(inbox/'ok.xlsx').symlink_to(other)
            return real_open(path,flags,*a,**kw)
        def reading(fd,n):read_calls.append(fd);return real_read(fd,n)
        with patch.object(os,'open',opening),patch.object(os,'read',reading):
            with self.assertRaises(DeltaRefusal):WV.read_inbox(self.d,'ok.xlsx',max_bytes=WB.LIMITS['compressed_bytes'])
        self.assertEqual(read_calls,[])

    def test_replacement_during_read_is_stale(self):
        inbox,raw=self.workbook();read=os.read;done=[]
        def reading(fd,n):
            data=read(fd,n)
            if not done:
                done.append(1);(inbox/'replacement.xlsx').write_bytes(raw);os.replace(inbox/'replacement.xlsx',inbox/'ok.xlsx')
            return data
        with patch.object(os,'read',reading):
            with self.assertRaises(DeltaRefusal) as cm:WV.read_inbox(self.d,'ok.xlsx',max_bytes=WB.LIMITS['compressed_bytes'])
        self.assertEqual(cm.exception.code,'WB_STALE')

    def test_growing_file_stops_at_limit(self):
        inbox,raw=self.workbook();(inbox/'ok.xlsx').write_bytes(b'x'*100);read=os.read;counts=[]
        def reading(fd,n):
            counts.append(n)
            if len(counts)==1:
                with (inbox/'ok.xlsx').open('ab') as f:f.write(b'x'*1000)
            return read(fd,n)
        with patch.object(os,'read',reading):
            with self.assertRaises(DeltaRefusal) as cm:WV.read_inbox(self.d,'ok.xlsx',max_bytes=200)
        self.assertEqual(cm.exception.code,'WB_LIMIT');self.assertLessEqual(sum(counts),201)

    def test_valid_noedit_edit_and_replaced_before_save(self):
        inbox,raw=self.workbook();s=self.server()
        for lang in ['en','fr']:
            self.assertIn('data-wb-state="NO_EDIT"',self.request(s,lang,'ok.xlsx')[1])
        w=load_workbook(io.BytesIO(raw));w['Inputs']['E2']=42;b=io.BytesIO();w.save(b);changed=b.getvalue();(inbox/'edit.xlsx').write_bytes(changed)
        ins=WB.inspect(self.d,changed,'edit.xlsx',project=self.pid);self.assertEqual(ins['result']['new']['end_cash'],'8')
        outside=Path(self.tmp.name)/'outside.xlsx';outside.write_bytes(changed);(inbox/'edit.xlsx').unlink();(inbox/'edit.xlsx').symlink_to(outside)
        before=(self.d.root/'review/research.jsonl').read_bytes()
        self.assertEqual(self.request(s,'en','edit.xlsx',True,ins['preview_id'])[0],409)
        self.assertEqual(before,(self.d.root/'review/research.jsonl').read_bytes())
        (inbox/'edit.xlsx').unlink();(inbox/'edit.xlsx').write_bytes(changed)
        self.assertEqual(self.request(s,'en','edit.xlsx',True,ins['preview_id'])[0],303)
        self.assertEqual(self.request(s,'en','edit.xlsx',True,ins['preview_id'])[0],303)

    def test_export_snapshot_tracks_withdrawal_without_changing_history(self):
        def snap():
            blob=PP.export3(self.d,P.get(self.d,self.pid));v=PP.verify3(blob)
            self.assertEqual(v['arithmetic']['state'],'REPRODUCED');self.assertEqual(v['plans']['state'],'REPRODUCED')
            x=v['source_status_at_export'];self.assertFalse(x['trusted_for_recipient_support']);self.assertEqual(x['recipient_current_support'],'NOT_CHECKED_HERE')
            return next(r for r in x['observation']['rows'] if r['plan']==self.pq['id']+'@1')
        self.assertEqual(snap()['claim'],'LISTED_OBLIGATIONS_COVERED')
        for state in ['SOURCE_CHANGED','SOURCE_MISSING','SOURCE_UNREADABLE']:
            with self.subTest(state=state):
                if state=='SOURCE_CHANGED':self.src.write_bytes(self.orig+b'\nchanged')
                elif state=='SOURCE_MISSING':self.src.unlink()
                else:self.src.write_bytes(self.orig);self.src.chmod(0)
                r=snap();self.assertEqual(r['claim'],'NOT_SHOWN');self.assertEqual({c['state'] for c in r['contexts']},{state})
        self.src.chmod(0o644);self.src.write_bytes(self.orig);self.assertEqual(snap()['claim'],'LISTED_OBLIGATIONS_COVERED')

    def test_package_page_reports_changed_source_in_en_fr(self):
        self.src.write_bytes(self.orig+b'\nchanged');s=self.server()
        inbox=self.d.root/'packages/inbox';inbox.mkdir(parents=True,exist_ok=True)
        (inbox/'received.zip').write_bytes(PP.export3(self.d,P.get(self.d,self.pid)))
        for lang in ['en','fr']:
            for path,params in [('/project/package',{'pid':self.pid}),('/project/received',{'f':'received.zip'})]:
                with self.subTest(lang=lang,path=path):
                    c=http.client.HTTPConnection('127.0.0.1',s.server_address[1],timeout=10)
                    c.request('GET',path+'?'+urllib.parse.urlencode(params|{'lang':lang}));r=c.getresponse();page=r.read().decode();c.close()
                    self.assertEqual(r.status,200);self.assertIn('data-package-source-status="1"',page);self.assertIn('SOURCE_CHANGED',page);self.assertIn('NOT_SHOWN',page)

    def test_snapshot_binding_tamper_legacy_and_old_reader_refusal(self):
        blob=PP.export3(self.d,P.get(self.d,self.pid));z=zipfile.ZipFile(io.BytesIO(blob));parts={n:z.read(n) for n in z.namelist()};m=json.loads(parts['MANIFEST.json']);plans=json.loads(parts['plans.json'])
        # A legacy reader refuses this declared extension rather than silently discarding it.
        with patch.object(PP,'SEMANTICS_IMPLEMENTED',tuple(x for x in PP.SEMANTICS_IMPLEMENTED if x!=PP.SOURCE_STATUS_SEMANTICS)):
            self.assertEqual(PP.verify3(blob)['integrity']['code'],'PACKAGE_SCHEMA_UNSUPPORTED')
        def repack():
            parts['plans.json']=PP._j(plans);m['components']['plans.json']['sha256']=hashlib.sha256(parts['plans.json']).hexdigest();parts['MANIFEST.json']=PP._j(m);b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as zz:
                for n,v in parts.items():zz.writestr(n,v)
            return b.getvalue()
        plans['source_status_at_export']['rows'][0]['plan_sha256']='0'*64
        self.assertEqual(PP.verify3(repack())['integrity']['code'],'PACKAGE_INVALID')
        plans.pop('source_status_at_export');m['required_semantics'].remove(PP.SOURCE_STATUS_SEMANTICS)
        v=PP.verify3(repack());self.assertEqual(v['plans']['state'],'REPRODUCED');self.assertEqual(v['source_status_at_export']['state'],'NOT_RECORDED')

if __name__=='__main__':unittest.main()
