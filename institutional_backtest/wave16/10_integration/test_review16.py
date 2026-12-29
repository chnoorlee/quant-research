import unittest
from review16 import compare, check_engine, pairs, result


class Review(unittest.TestCase):
    def test_closure_then_restriction(self):
        self.assertEqual(pairs([['A','B','C'],['D']],{'A','C','D'}),{('A','C')})

    def test_mismatched_weight(self):
        d=result()
        x=dict(permission=False,returns_read=False,stops=[],components=d["components"],
               edge_reasons=[[u,v,sorted({r.split(':')[0] for r in labels})]
                             for u,v,labels in d["edges"]],
               exact_weights=[[k,d["metrics"]["base_weight"],v] for k,v
                              in d["metrics"]["group_weights"].items()])
        check_engine(x,d)
        x['exact_weights'][0][2]='0'
        with self.assertRaises(ValueError):
            check_engine(x,d)

    def test_no_implicit_access(self):
        with self.assertRaises(ValueError):
            compare(result(),dict(read_permitted=True,strict_admissions=0))
