import tempfile
import unittest
from score import align,union
from reviews import validate,approved_metrics
from core import *

class TestBench(unittest.TestCase):
    def test_ambiguous_repeat(self):
        s="Điều 1\nĐiều 1"
        self.assertEqual(align("Điều 1",s,[0,len(s)],0),[])
        self.assertEqual(align("Điều 1",s,[7,13],6),[[7,13]])
    def test_unicode(self):
        self.assertEqual(align("đủ", "😀 đủ.",[0,5],0),[[2,4]])
    def test_overlap(self):
        self.assertEqual(union([[0,6],[1,3],[5,8]]),[[0,8]])
    def test_payload_not_locator_or_prefix(self):
        self.assertEqual(align("b", "a b c",[0,5],0),[[2,3]])
        self.assertEqual(align("Điều 1 > b","a b c",[0,5],0),[])
    def test_significant_characters(self):
        for changed in ["được 2.","không được 3.","không được 2!"]:
            self.assertEqual(align(changed,"không được 2.",[0,13],0) if not changed.startswith("được") else align("họ "+changed,"họ không được 2.",[0,16],0),[])
    def test_gold(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/"d").mkdir();s="Điều 1\nĐiều 1";(p/"d"/"canonical").write_bytes(s.encode())
            r=dict(document_id="d",document_version_id="1")
            save(p/"scheduled.json",[r])
            u=dict(unit_id="a",document_id="d",version_id="1",canonical_hash=digest(s.encode()),kind="article",component_id="main",parent_unit_id=None,
                legal_address=["Điều 1"],required_context_ids=[],status="approved",reviewer_id="review",source_spans=[[0,6]],quotes=["Điều 1"])
            validate(p,[u,dict(u,unit_id="b",component_id="annex",source_spans=[[7,13]])])
            for bad in [dict(canonical_hash="wrong"),dict(source_spans=[[1,7]]),dict(source_spans=[[0,14]])]:
                with self.assertRaises(ValueError):validate(p,[dict(u,**bad)])
            metrics=list(approved_metrics(p,r,"A",[],s))
            self.assertTrue(all(not row[2] and row[1] is None for row in metrics))

if __name__=="__main__": unittest.main()

