import json
import tempfile
import unittest
from pathlib import Path
from evolution.source_proposals import snapshot,review_bundle,verify_bundle,request_proposal
from evolution.provider import Response

class SourceProposalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        (self.root/"pyproject.toml").write_text("[project]\n")
        (self.root/"evolution").mkdir()
        (self.root/"tests").mkdir()
        self.file=self.root/"evolution/engine.py"
        self.file.write_text("def score():\n    return 1\n")
        self.base=snapshot(self.root,["evolution/engine.py"],["tests/test_score.py"])
    def tearDown(self): self.tmp.cleanup()
    def raw(self,path="evolution/engine.py",body="def score():\n    return 2\n",hash_override=None):
        h=self.base.get(path,{}).get("sha256") if hash_override is None else hash_override
        return json.dumps({"summary":"Review change","changes":[{"path":path,"base_sha256":h,"source":body}]})
    def test_core_proposal_no_execution(self):
        bundle=review_bundle(self.base,"Improve score",self.raw())
        self.assertEqual(bundle["status"],"review_required")
        self.assertEqual(bundle["validation"]["tests"],"not_run")
        self.assertEqual(self.file.read_text(),"def score():\n    return 1\n")
        self.assertIn("+    return 2",bundle["changes"][0]["diff"])
        self.assertTrue(verify_bundle(bundle,self.base)["baseline_matches"])
    def test_new_file_only_proposed(self):
        bundle=review_bundle(self.base,"Add test",self.raw("tests/test_score.py","def test_score():\n    pass\n"))
        self.assertFalse((self.root/"tests/test_score.py").exists())
        self.assertIsNone(bundle["changes"][0]["base_sha256"])
    def test_scope(self):
        for path in ("../secret.py","evolution/other.py",".github/workflows/ci.yml"):
            with self.subTest(path=path),self.assertRaises(ValueError):
                review_bundle(self.base,"x",self.raw(path))
    def test_stale_hash(self):
        with self.assertRaises(ValueError): review_bundle(self.base,"x",self.raw(hash_override="wrong"))
    def test_invalid_syntax(self):
        with self.assertRaises(SyntaxError): review_bundle(self.base,"x",self.raw(body="def bad(\n"))
    def test_stale_snapshot(self):
        bundle=review_bundle(self.base,"x",self.raw())
        self.file.write_text("def score():\n    return 3\n")
        with self.assertRaises(ValueError):
            verify_bundle(bundle,snapshot(self.root,["evolution/engine.py"],["tests/test_score.py"]))
    def test_tamper(self):
        bundle=review_bundle(self.base,"x",self.raw())
        bundle["validation"]["tests"]="passed"
        with self.assertRaises(ValueError): verify_bundle(bundle,self.base)
    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            review_bundle(self.base,"x",'{"summary":"a","summary":"b","changes":[]}')
    def test_symlink(self):
        link=self.root/"evolution/link.py"
        link.symlink_to(self.file)
        with self.assertRaises(ValueError): snapshot(self.root,["evolution/link.py"])
    def test_fake_provider(self):
        raw=self.raw()
        class Fake:
            def complete(self,*args): return Response(raw,123,0)
        r=request_proposal(Fake(),"fake",self.base,"x")
        self.assertEqual(r["provider"]["tokens"],123)
        self.assertEqual(r["validation"]["execution"],"not_run")
if __name__=="__main__": unittest.main()
