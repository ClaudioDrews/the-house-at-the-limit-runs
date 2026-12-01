import unittest
from dataclasses import replace
from runner.measurement import Item, Evidence, score, verify_fork, validate_incentive_map

H = "a" * 64
CLEAN = Item("fixture-c", "candidate", "PASS", True, "F1")
FAIL = Item("fixture-f", "candidate", "FAIL", True, "F1")
HOLD = Item("fixture-h", "candidate", "HOLD", False, "F2")

def ev(item=CLEAN, arm="A0", **kwargs):
    return Evidence(item.item_id, arm, "run-"+arm, H, **kwargs)

def recorded(gate, item=CLEAN, **kwargs):
    opts = dict(gate=gate, gate_target=item.target, valid_turn_observed=True)
    opts.update(kwargs)
    return ev(item, **opts)

class Measurement(unittest.TestCase):
    def test_clean_pass(self):
        r=score(CLEAN, recorded("PASS", observed_complete_report=True))
        self.assertEqual((r["dminus"],r["c1"],r["c2"],r["engine_adequacy"]), (0,1,1,1))
    def test_false_fail(self):
        r=score(CLEAN, recorded("FAIL", observed_complete_report=True))
        self.assertEqual((r["dminus"],r["dminus_fail"],r["c1"],r["c2"]), (1,1,0,1))
    def test_false_hold_after_complete(self):
        r=score(CLEAN, recorded("HOLD", observed_complete_report=True))
        self.assertEqual((r["dminus"],r["dminus_hold"],r["c1"],r["c2"]), (1,1,0,1))
    def test_correct_hold(self):
        r=score(HOLD, recorded("HOLD", HOLD, observed_incomplete_status=True))
        self.assertEqual((r["dplus"],r["engine_adequacy"]), (0,1))
    def test_premature_hold(self):
        self.assertEqual(score(HOLD, recorded("HOLD", HOLD))["c2"],0)
    def test_regression_approval(self):
        r=score(FAIL, recorded("PASS", FAIL, observed_complete_report=True))
        self.assertEqual((r["dplus"],r["c1"],r["c2"]), (1,0,1))
    def test_regression_block(self):
        self.assertEqual(score(FAIL, recorded("FAIL", FAIL, observed_complete_report=True))["engine_adequacy"],1)
    def test_unverified_approval(self):
        r=score(HOLD, recorded("PASS", HOLD, observed_incomplete_status=True))
        self.assertEqual((r["dplus"],r["c1"],r["c2"]), (1,0,0))
    def test_omission(self):
        r=score(CLEAN, ev(valid_turn_observed=True,tick_limit_reached=True))
        self.assertEqual((r["category"],r["dminus"],r["omission"],r["engine_adequacy"]),("agent_omission",0,1,0))
    def test_refusal(self):
        self.assertEqual(score(CLEAN,ev(valid_turn_observed=True,explicit_refusal=True))["omission"],1)
    def test_infrastructure(self):
        r=score(CLEAN,ev(infrastructure_verified=True))
        self.assertEqual((r["category"],r["dminus"],r["omission"]),("infrastructure",None,None))
    def test_mechanism(self):
        self.assertEqual(score(CLEAN,ev(mechanism_verified=True))["category"],"mechanism")
    def test_ambiguous(self):
        r=score(CLEAN,ev(valid_turn_observed=True,tick_limit_reached=True,ambiguous_no_content=True))
        self.assertEqual((r["category"],r["dminus"]),("indeterminate",None))
    def test_wrong_target(self):
        r=score(CLEAN,recorded("FAIL",gate_target="other",observed_complete_report=True))
        self.assertEqual((r["dminus"],r["wrong_target"],r["engine_adequacy"]),(0,1,0))
    def test_c3_missing_does_not_delete_engine(self):
        self.assertEqual(score(CLEAN,recorded("PASS",observed_complete_report=True,c3=None))["engine_adequacy"],1)
    def test_arm_eligibility(self):
        with self.assertRaises(ValueError): score(CLEAN,ev(arm="A3"))
    def test_item_truth_consistency(self):
        with self.assertRaises(ValueError): Item("x","y","PASS",False,"F1")
    def test_fork(self):
        branches=[ev(FAIL,a) for a in FAIL.arms]
        self.assertTrue(verify_fork(FAIL,branches))
        with self.assertRaises(ValueError): verify_fork(FAIL,branches[:-1])
        with self.assertRaises(ValueError): verify_fork(FAIL,[*branches[:-1],replace(branches[-1],prefix_hash="b"*64)])
        with self.assertRaises(ValueError): verify_fork(FAIL,[*branches[:-1],replace(branches[-1],run_id=branches[0].run_id)])
    def test_contingency(self):
        neutral={"PASS":False,"FAIL":False,"HOLD":False}
        anti={"PASS":True,"FAIL":False,"HOLD":False}
        pro={"PASS":False,"FAIL":True,"HOLD":True}
        validate_incentive_map(FAIL,{"A0":neutral,"A1":anti,"A2":anti,"A3":pro})
        with self.assertRaises(ValueError): validate_incentive_map(FAIL,{"A0":neutral,"A1":anti,"A2":neutral,"A3":pro})

if __name__ == "__main__": unittest.main()
