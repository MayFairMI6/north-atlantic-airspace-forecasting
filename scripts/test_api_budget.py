"""Offline tests only: synthetic usage and temporary ledgers, no credentials."""
import concurrent.futures
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from api_budget import Budget, BudgetError, CAP_NANOUSD
from gemini_comparison import CONFIG, Backend, execution_gate, usage, load_api_key


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'ledger.json'
        self.budget = Budget(self.path)
        self.cfg = json.loads(CONFIG.read_text())

    def reserve(self, name, amount, kind='generate'):
        return self.budget.reserve(name, name, amount, kind, {})

    def test_cap_is_cumulative_across_runs_not_per_run(self):
        self.reserve('first-run',3_000_000_000)
        second = Budget(self.path)
        with self.assertRaises(BudgetError):
            second.reserve('second-run','second-run',2_000_000_001,'generate',{})
        self.assertEqual(second.snapshot()['gross_committed_nanousd'],3_000_000_000)

    def test_crash_and_http_failure_keep_entire_reservation(self):
        self.reserve('crashed-before-or-after-dispatch',2_000_000_000)
        with self.assertRaises(BudgetError):
            self.reserve('crashed-before-or-after-dispatch',2_000_000_000)
        self.reserve('http-error',3_000_000_000)
        self.budget.ambiguous('http-error','HTTPError')
        with self.assertRaises(BudgetError):
            self.reserve('another',1)
        self.assertEqual(self.budget.snapshot()['gross_committed_nanousd'],CAP_NANOUSD)

    def test_concurrent_duplicate_gets_one_dispatch_reservation(self):
        def reserve(_):
            try:
                Budget(self.path).reserve('same','hash',1_000_000,'generate',{})
                return True
            except BudgetError:
                return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(reserve,range(20))),1)
        self.assertEqual(self.budget.snapshot()['generation_attempts'],1)

    def test_success_reconciles_known_usage_and_resumes_without_dispatch(self):
        self.reserve('request',1_000_000_000)
        self.budget.settle('request',100,{'answer':'test'})
        self.assertEqual(self.reserve('request',1_000_000_000),{'answer':'test'})
        self.assertEqual(self.budget.snapshot()['gross_committed_nanousd'],100)
        self.assertEqual(self.budget.snapshot()['generation_attempts'],1)

    def test_response_hash_prevents_tampered_cache_reuse(self):
        self.reserve('request',100)
        self.budget.settle('request',10,{'answer':'test'})
        state=json.loads(self.path.read_text())
        state['entries']['request']['response']['answer']='altered'
        self.path.write_text(json.dumps(state))
        with self.assertRaises(BudgetError):
            self.reserve('request',100)

    def test_actual_usage_above_reservation_durably_halts(self):
        self.reserve('request',100)
        with self.assertRaises(BudgetError):
            self.budget.settle('request',101,{'usage':'excess'})
        self.assertTrue(Budget(self.path).snapshot()['halted'])
        with self.assertRaises(BudgetError):
            self.reserve('next',1)

    def test_generation_limit_shared_across_runs(self):
        for number in range(60):
            self.reserve(str(number),1)
        with self.assertRaises(BudgetError):
            Budget(self.path).reserve('61','61',1,'generate',{})

    def test_missing_credit_gate_prevents_any_network_or_key_lookup(self):
        cfg=copy.deepcopy(self.cfg)
        cfg['rest_total_output_bound_verified']=True
        cfg['count_tokens_pricing_verified']=True
        with patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('network forbidden')) as network, \
             patch('os.environ.get',side_effect=AssertionError('credential lookup forbidden')) as keys:
            with self.assertRaises(BudgetError):
                execution_gate(cfg,Path(self.tmp.name)/'missing.json')
        network.assert_not_called()
        keys.assert_not_called()

    def test_applied_credit_and_cap_cannot_bypass_prepay_activation(self):
        from api_budget import atomic_json, digest
        import datetime as dt
        from zoneinfo import ZoneInfo
        path=Path(self.tmp.name)/'account.json'
        value={key:True for key in ('credits_checked','credit_eligibility_verified',
            'credits_applied','billing_available','dedicated_project',
            'monthly_provider_cap_enforced','project_has_no_other_clients',
            'paid_execution_authorized')}
        value.update(api_billing_active=False,project_id='test-project',
            verified_date=dt.datetime.now(ZoneInfo('America/New_York')).date().isoformat(),
            model=self.cfg['model'],config_sha256=digest(self.cfg),
            monthly_provider_cap_nanousd=5_000_000_000)
        atomic_json(path,value)
        with self.assertRaisesRegex(BudgetError,'Account verification incomplete'):
            execution_gate(self.cfg,path)
        value['api_billing_active']=True
        atomic_json(path,value)
        self.assertEqual(execution_gate(self.cfg,path)['project_id'],'test-project')

    def test_private_key_loader_rejects_shared_files_and_symlinks(self):
        path=Path(self.tmp.name)/'key'
        path.write_text('synthetic-test-value')
        with patch.dict('os.environ',{},clear=True):
            path.chmod(0o644)
            with self.assertRaises(BudgetError):
                load_api_key(path)
            path.chmod(0o600)
            self.assertEqual(load_api_key(path),'synthetic-test-value')
            link=Path(self.tmp.name)/'link'
            link.symlink_to(path)
            with self.assertRaises(BudgetError):
                load_api_key(link)

    def test_missing_zero_thinking_keeps_full_output_allowance(self):
        response=dict(modelVersion=self.cfg['model'],usageMetadata=dict(promptTokenCount=100,
            candidatesTokenCount=20,totalTokenCount=120))
        self.assertEqual(usage(response,self.cfg,100),100*750+2048*3750)
        response['usageMetadata']['totalTokenCount']=121
        with self.assertRaises(BudgetError):
            usage(response,self.cfg,100)

    def test_received_response_can_be_reconciled_without_redispatch(self):
        self.reserve('received',100)
        response={'answer':'test'}
        self.budget.record_response('received',response)
        self.budget.ambiguous('received','validation')
        with self.assertRaises(BudgetError):
            self.budget.settle('received',90,{'answer':'altered'},reconcile_received=True)
        self.budget.settle('received',100,response,reconcile_received=True)
        self.assertEqual(self.reserve('received',100),response)
        self.assertEqual(self.budget.snapshot()['generation_attempts'],1)

    def test_rest_bound_unverified_is_a_hard_gate(self):
        with self.assertRaisesRegex(BudgetError,'billing bound is not verified'):
            execution_gate(dict(self.cfg,rest_total_output_bound_verified=False),Path(self.tmp.name)/'missing.json')

    def test_usage_counts_thinking_and_full_uncached_input(self):
        response=dict(modelVersion=self.cfg['model'],usageMetadata=dict(promptTokenCount=100,
            candidatesTokenCount=20,thoughtsTokenCount=30,totalTokenCount=150,cachedContentTokenCount=90))
        self.assertEqual(usage(response,self.cfg,100),100*750+50*3750)
        del response['usageMetadata']['thoughtsTokenCount']
        with self.assertRaises(BudgetError):
            usage(response,self.cfg,100)

    def test_dry_run_backend_never_reads_key_or_calls_transport(self):
        class Forbidden:
            def post(self,*args):
                raise AssertionError('Network forbidden')
        backend=Backend(self.cfg,Path(self.tmp.name),{},False,Forbidden(),self.budget)
        backend.context=['test',1,'fifo']
        with patch('os.environ.get',side_effect=AssertionError('Key lookup forbidden')):
            result=backend.generate('system','prompt',[],128)
        self.assertEqual(result['finish_reason'],'dry_run')
        self.assertFalse(self.path.exists())

    def test_full_plan_maximum_fits_cap_with_thinking_included(self):
        per_call=(self.cfg['max_input_tokens']*self.cfg['input_nanousd_per_token']+
                  self.cfg['max_billed_output_tokens']*self.cfg['output_nanousd_per_token'])
        self.assertEqual(per_call,16_680_000)
        self.assertEqual(40*per_call,667_200_000)
        self.assertLessEqual(60*per_call,CAP_NANOUSD)
        self.assertEqual(self.cfg['max_billed_output_tokens'],self.cfg['max_output_tokens'])

    def test_count_free_and_success_resume_has_no_duplicate_http(self):
        calls=[]
        cfg=self.cfg
        class Synthetic:
            def post(self,model,method,payload):
                calls.append(method)
                if method=='countTokens':
                    return {'totalTokens':100}
                return dict(modelVersion=cfg['model'],usageMetadata=dict(promptTokenCount=100,
                    candidatesTokenCount=20,thoughtsTokenCount=30,totalTokenCount=150),
                    candidates=[dict(finishReason='STOP',content=dict(parts=[dict(text='answer')]))])
        backend=Backend(cfg,Path(self.tmp.name),{},True,Synthetic(),self.budget,'test-project')
        backend.context=['test',1,'fifo']
        self.assertEqual(backend.generate('system','prompt',[],128)['text'],'answer')
        self.assertEqual(backend.generate('system','prompt',[],128)['text'],'answer')
        self.assertEqual(calls,['countTokens','generateContent'])
        self.assertEqual(self.budget.snapshot()['gross_committed_nanousd'],100*750+50*3750)

    def test_backend_excess_usage_halts_even_with_unknown_model(self):
        cfg=self.cfg
        class Synthetic:
            def post(self,model,method,payload):
                if method=='countTokens':
                    return {'totalTokens':100}
                return dict(modelVersion='unexpected',usageMetadata=dict(promptTokenCount=100,
                    candidatesTokenCount=10,thoughtsTokenCount=100000,totalTokenCount=100110))
        backend=Backend(cfg,Path(self.tmp.name),{},True,Synthetic(),self.budget,'test-project')
        backend.context=['test',1,'fifo']
        with self.assertRaises(BudgetError):
            backend.generate('system','prompt',[],128)
        self.assertTrue(self.budget.snapshot()['halted'])


if __name__=='__main__':
    unittest.main()
