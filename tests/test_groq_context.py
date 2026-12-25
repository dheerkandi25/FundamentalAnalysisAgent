import asyncio
from copy import deepcopy
import json
import time
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from investment_firm.agents.compact import compact_context, estimated_tokens, fit_context, replace_ids
from investment_firm.providers import groq
from investment_firm.providers.litellm_gateway import CitationClient


class GroqContextTests(unittest.TestCase):
    def test_compact_facts_keep_precision_dates_and_traceable_ids(self):
        facts = [{'id': f'fact:{year}', 'metric': 'revenue', 'unit': 'USD', 'value': 123.456789 + year,
                  'period_end': f'{year}-12-31', 'filed': f'{year+1}-02-01'} for year in range(2019, 2026)]
        context = {'facts': facts, 'excerpts': [{'id': 'excerpt:1', 'text': 'Relevant source sentence. ' * 100,
                                               'filed': '2026-02-01', 'title': 'Annual report'}]}
        original = deepcopy(context)
        aliases = {fact['id']: f'E{index:03d}' for index, fact in enumerate(facts)} | {'excerpt:1': 'E099'}
        compact = compact_context(context, aliases)
        restored = replace_ids(compact, {value: key for key, value in aliases.items()})
        rows = restored['facts']['annual_series']['revenue']['rows']
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[-1], ['fact:2025', '2025-12-31', facts[-1]['value'], '2026-02-01'])
        self.assertIn('[truncated]', compact['excerpts'][0]['text'])
        self.assertIn('Do not claim to have reviewed omitted text', compact['prompt_coverage'])
        self.assertEqual(context, original)

    def test_adaptive_fit_preserves_client_question_and_open_issues(self):
        context = {'mandate': 'Research recurring demand.', 'question': 'What could impair cash generation?',
            'excerpts': [{'id': f'excerpt:{index}', 'text': 'Document evidence about demand and customer risk. ' * 100}
                         for index in range(4)],
            'research': {'summary': 'Initial research.', 'claims': [],
                         'questions': [{'question': 'Check refinancing.', 'priority': 'critical'}],
                         'unresolved': ['Debt maturities are unavailable.']}}
        smaller = compact_context(context, {}, periods=2, passage_count=2, passage_chars=350, claim_count=1)
        limit = estimated_tokens(json.dumps(smaller))
        text = fit_context(context, {}, json.dumps, '', limit)
        fitted = json.loads(text)
        self.assertEqual(fitted['mandate'], context['mandate'])
        self.assertEqual(fitted['question'], context['question'])
        self.assertEqual(fitted['research']['questions'], context['research']['questions'])
        self.assertEqual(fitted['research']['unresolved'], context['research']['unresolved'])
        self.assertEqual(len(fitted['excerpts']), 2)
        self.assertLessEqual(estimated_tokens(text), limit)

    def test_oversized_client_request_is_not_silently_truncated(self):
        with self.assertRaisesRegex(ValueError, 'preserving the client request'):
            fit_context({'question': 'Specific client question. ' * 1000}, {}, json.dumps, '', 200)

    def test_prior_questions_reference_identical_dispatched_criteria_only(self):
        asked = {'question': 'How large is debt?', 'priority': 'critical', 'reason': 'Risk',
                 'acceptance_criteria': 'Find the maturity schedule.'}
        other = asked | {'question': 'What is historical coverage?'}
        context = {'questions_to_research': ['How large is debt? Acceptance criteria: Find the maturity schedule.'],
                   'previous_lead': {'questions': [asked, other]}}
        view = compact_context(context, {})
        self.assertEqual(view['questions_to_research'], context['questions_to_research'])
        self.assertEqual(view['previous_lead']['questions'][0]['question_index_zero_based'], 0)
        self.assertEqual(view['previous_lead']['questions'][1], other)
        self.assertEqual(context['previous_lead']['questions'][0], asked)

    def test_warning_grouping_preserves_every_metric_period_and_other_warning(self):
        suffix = ': differing disclosures; latest filed value selected. Inspect restatements.'
        context = {'warnings': ['revenue 2024-12-31' + suffix, 'revenue 2025-12-31' + suffix,
                                'cash 2025-12-31' + suffix, 'Annual filing is stale.']}
        compact = compact_context(context, {})
        warnings = compact['warnings']
        self.assertEqual(warnings['differing_disclosures_latest_filed_selected_inspect_restatements'], {
            'revenue': ['2024-12-31', '2025-12-31'], 'cash': ['2025-12-31']})
        self.assertEqual(warnings['other'], ['Annual filing is stale.'])

    def test_rate_headers_schedule_next_call_without_retrying(self):
        self.addCleanup(groq._windows.clear)
        response = httpx.Response(200, headers={'x-ratelimit-reset-tokens': '2.5s',
            'x-ratelimit-remaining-requests': '0', 'x-ratelimit-reset-requests': '1m2s'})
        before = time.monotonic()
        asyncio.run(groq.observe_quota(response, 'test-rate-key'))
        self.assertGreaterEqual(groq._windows['test-rate-key'], before + 62)
        self.assertAlmostEqual(groq.reset_seconds('1m2.5s'), 62.5)
        self.assertAlmostEqual(groq.reset_seconds('25ms'), .025)

        async def release(_):
            groq._windows.clear()

        client = groq.GroqClient('test-rate-key')
        with patch.object(groq.asyncio, 'sleep', new_callable=AsyncMock, side_effect=release) as sleep, \
             patch.object(CitationClient, 'acompletion', new_callable=AsyncMock, return_value={'ok': True}) as completion:
            result = asyncio.run(client.acompletion('groq/test', [], None))
        sleep.assert_awaited_once()
        completion.assert_awaited_once()
        self.assertEqual(result, {'ok': True})
