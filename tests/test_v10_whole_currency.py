"""Explicit whole-currency source amounts must survive citation and workbook use."""
import unittest
from v9.delta import tables as TB, ctxbind as CB


def doc(caption):
    return ('<table><caption>'+caption+'</caption><tr><th>Item</th><th>January 3, 2027</th></tr><tr><td>Payment due</td><td>30</td></tr></table>').encode()


class WholeCurrency(unittest.TestCase):
    def test_explicit_whole_currency_is_scale_one(self):
        for phrase, currency in [('whole U.S. dollars','USD'),('whole Canadian dollars','CAD'),('whole USD','USD'),('whole EUR','EUR'),('whole GBP','GBP')]:
            with self.subTest(phrase=phrase):
                p=CB.propose(doc('Amounts in '+phrase),0,1,1)
                self.assertEqual(p['fields']['scale'].get('value'),'1')
                self.assertEqual(p['fields']['currency'].get('value'),currency)
                self.assertEqual(p['value']['value'],'30')

    def test_unqualified_or_missing_scale_is_not_guessed(self):
        for phrase in ['USD','dollars','whole dollars','$','whole $','whole USDollars','whole CADmillion']:
            with self.subTest(phrase=phrase):
                self.assertEqual(TB.unit_statements(phrase),[])

    def test_competing_scales_and_currencies_do_not_silently_pick_whole(self):
        for phrase in ['whole USD; USD millions','whole USD millions','whole USD; whole CAD']:
            with self.subTest(phrase=phrase):
                p=CB.propose(doc(phrase),0,1,1)
                self.assertEqual(p['structure']['table_unit'],'UNIT_CONFLICT')
                self.assertNotEqual(p['fields']['scale'].get('value'),'1')

    def test_existing_scaled_statements_remain_exact(self):
        for phrase,currency,scale in [('in thousands of Canadian dollars','CAD',1000),('USD millions','USD',1000000),('in billions of euros','EUR',1000000000)]:
            self.assertEqual(TB.unit_statements(phrase),[{'text':phrase,'scale':scale,'currency':currency}])

    def test_one_table_cannot_override_another_tables_explicit_unit(self):
        raw=doc('whole USD')+doc('USD millions')
        self.assertEqual(CB.propose(raw,0,1,1)['fields']['scale'].get('value'),'1')
        self.assertEqual(CB.propose(raw,1,1,1)['fields']['scale'].get('value'),'1000000')

if __name__=='__main__': unittest.main()
