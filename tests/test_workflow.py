from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from google.adk.agents import LlmAgent

from investment_firm.agents.contracts import cited_output_schema, validate_report
from investment_firm.agents.runtime import ADKRuntime, OfflineLlm
from investment_firm.budget import Budget
from investment_firm.config import Settings
from investment_firm.models import ResearchRequest
from investment_firm.reporting import markdown
from investment_firm.storage import Store
from investment_firm.workflow import Workflow


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = Settings(data_dir=Path(self.temp.name))
        self.store = Store(self.settings.data_dir)

    def execute(self, request=None, settings=None):
        workflow = Workflow(settings or self.settings, self.store)
        run_id = workflow.submit(request or ResearchRequest.parse({}))
        return workflow.execute(run_id)

    def test_real_adk_agents_and_offline_end_to_end(self):
        runtime = ADKRuntime('demo', self.settings, Budget(self.settings))
        self.assertIsInstance(runtime.build_agent('researcher', {}), LlmAgent)
        with patch('socket.create_connection', side_effect=AssertionError('Demo must not use the network')):
            run = self.execute()
        self.assertEqual(run['status'], 'completed', run.get('error'))
        report = run['report']
        self.assertEqual(report['decision'], 'watchlist')
        self.assertEqual(len(report['rounds']), 2)
        self.assertEqual(report['usage']['model_requests'], 13)
        self.assertEqual(report['usage']['input_tokens'], 0)
        self.assertIn('FICTIONAL DEMO', markdown(report))
        self.assertTrue(report['dossier']['snapshots'])
        self.assertEqual({e['agent'] for e in run['events']} - {'orchestrator'}, {'researcher', 'business_quality', 'financial_health', 'valuation', 'challenger', 'lead_analyst', 'client'})

    def test_adk_state_passes_reviews_and_hides_previous_lead_from_challenger(self):
        seen = {}

        class ProbeModel(OfflineLlm):
            async def generate_content_async(self, llm_request, stream=False):
                seen[self.role] = str(llm_request.config.system_instruction)
                async for response in super().generate_content_async(llm_request, stream):
                    yield response

        runtime = ADKRuntime('demo', self.settings, Budget(self.settings))
        context = {'round': 2, 'previous_lead': {'summary': 'PRIVATE_PRIOR_VERDICT'}, 'previous_report': {'decision': 'PRIVATE_PARENT_VERDICT'}}
        import json
        with patch.object(runtime, '_model', side_effect=lambda role, ctx: ProbeModel(role=role, context_json=json.dumps(ctx))):
            outputs = runtime.review(context, set())
        self.assertIn('business_quality', outputs)
        self.assertIn('"specialists"', seen['lead_analyst'])
        self.assertIn('"challenger"', seen['lead_analyst'])
        self.assertIn('PRIVATE_PRIOR_VERDICT', seen['lead_analyst'])
        self.assertNotIn('PRIVATE_PRIOR_VERDICT', seen['challenger'])
        self.assertNotIn('PRIVATE_PARENT_VERDICT', seen['challenger'])

    def test_followup_versions_preserve_parent(self):
        parent = self.execute()
        child = self.execute(ResearchRequest.parse(parent['request'] | {'question': 'What is the refinancing risk?', 'parent_id': parent['id']}))
        self.assertEqual(child['report']['version'], 2)
        self.assertEqual(child['report']['parent_id'], parent['id'])
        self.assertEqual(self.store.get(parent['id'])['report']['version'], 1)
        self.assertIn('Your question', child['report']['client']['summary'])

    def test_round_limit_does_not_resolve_critical_question(self):
        run = self.execute(settings=replace(self.settings, max_rounds=1))
        self.assertEqual(run['status'], 'incomplete')
        self.assertEqual(run['report']['decision'], 'insufficient_evidence')
        self.assertTrue(run['report']['lead']['questions'])

    def test_model_budget_exhaustion_preserves_partial_report(self):
        run = self.execute(settings=replace(self.settings, max_calls=1))
        self.assertEqual(run['status'], 'incomplete')
        self.assertEqual(run['report']['decision'], 'insufficient_evidence')
        self.assertIn('budget', run['error'])
        self.assertTrue(run['report']['dossier']['facts'])
        self.assertTrue(run['report']['excerpts'])

    def test_unknown_citation_rejected(self):
        report = {'summary': 'A claim', 'claims': [{'text': 'Unsupported', 'evidence_ids': ['invented']}], 'questions': [], 'unresolved': [], 'recommendation': 'no_decision', 'thesis_breakers': []}
        with self.assertRaisesRegex(ValueError, 'unknown evidence'):
            validate_report(report, {'real-id'})

    def test_model_output_citations_are_constrained_to_snapshot(self):
        output_type = cited_output_schema({'real-id', 'other-id'})
        report = {'summary': 'A supported observation', 'claims': [{'text': 'A claim', 'evidence_ids': ['real-id']}],
                  'questions': [], 'unresolved': [], 'recommendation': 'no_decision', 'thesis_breakers': []}
        self.assertEqual(output_type.model_validate(report).model_dump(mode='json')['claims'][0]['evidence_ids'], ['real-id'])
        report['claims'][0]['evidence_ids'] = ['invented-id']
        with self.assertRaises(ValueError):
            output_type.model_validate(report)

    def test_cannot_execute_finished_run_twice(self):
        run = self.execute()
        with self.assertRaisesRegex(ValueError, 'Only a queued'):
            Workflow(self.settings, self.store).execute(run['id'])

    def test_restart_marks_unfinished_runs_interrupted(self):
        run_id = self.store.create({'ticker': 'ACME'})
        self.store.recover_interrupted()
        self.assertEqual(self.store.get(run_id)['status'], 'interrupted')

    def test_live_mode_requires_local_credentials(self):
        with self.assertRaisesRegex(ValueError, 'OPENROUTER_API_KEY'):
            Workflow(self.settings, self.store).submit(ResearchRequest.parse({'ticker': 'MSFT', 'mode': 'live', 'price': 100, 'price_date': '2026-12-01'}))


class RequestTests(unittest.TestCase):
    def test_live_requires_explicit_quote(self):
        with self.assertRaisesRegex(ValueError, 'explicitly supplied'):
            ResearchRequest.parse({'ticker': 'MSFT', 'mode': 'live', 'price_date': '2026-12-01'})

    def test_demo_cannot_masquerade_as_real_ticker(self):
        with self.assertRaisesRegex(ValueError, 'fictional'):
            ResearchRequest.parse({'ticker': 'MSFT'})

    def test_nonfinite_prices_rejected(self):
        for price in (float('nan'), float('inf'), -10, True):
            with self.assertRaises(ValueError):
                ResearchRequest.parse({'price': price})
