"""Persistent, bounded research → specialists → challenger → lead → client workflow."""

from dataclasses import asdict
from datetime import date
import logging

from .agents import Agent, ResearchAgent
from .agents.runtime import ADKRuntime
from .agents.requests import INITIAL_QUESTIONS, annual_matches, check_evidence, dispatch, relevant_specialists
from .budget import Budget, BudgetExceeded
from .finance import calculate
from .errors import public_error
from .models import ResearchRequest, utc_now
from .providers.demo import demo_dossier
from .providers.sec import SECProvider
from .providers.research import search_gaps

logger = logging.getLogger(__name__)


class Workflow:
    def __init__(self, settings, store):
        self.settings, self.store = settings, store

    def submit(self, request: ResearchRequest) -> str:
        if request.mode == 'live':
            self.settings.require_live()
        if request.parent_id:
            parent = self.store.get(request.parent_id)
            if parent['status'] not in ('completed', 'incomplete') or not parent['report']:
                raise ValueError('Follow-up requires a completed or incomplete report.')
            if parent['request']['ticker'] != request.ticker or parent['request']['mode'] != request.mode:
                raise ValueError('Follow-up must keep the parent ticker and mode.')
        return self.store.create(asdict(request))

    def execute(self, run_id: str, budget: Budget | None = None) -> dict:
        run = self.store.get(run_id)
        if run['status'] != 'queued':
            raise ValueError('Only a queued run may execute; start a new run to avoid duplicate API charges.')
        request = ResearchRequest.parse(run['request'])
        budget = budget or Budget(self.settings)
        event = lambda agent, message, payload=None: self.store.event(run_id, agent, message, payload)
        report = {'run_id': run_id, 'version': 1, 'parent_id': request.parent_id,
                  'provider': self.settings.provider if request.mode == 'live' else 'demo',
                  'created_at': utc_now(), 'request': asdict(request), 'rounds': [],
                  'decision': 'insufficient_evidence', 'guardrails': [], 'complete': False,
                  'usage': {}, 'limitations': [], 'source_rounds': []}
        sec = None
        try:
            self.store.update(run_id, 'researching')
            if request.mode == 'demo':
                dossier = demo_dossier(self.store)
                event('researcher', 'Loaded fictional ACME fixtures. No network or live AI is used.')
            else:
                self.settings.require_live()
                sec = SECProvider(self.settings, self.store, budget.checkpoint)
                dossier = sec.load(request.ticker, event)
            model = ADKRuntime(request.mode, self.settings, budget)
            budget.checkpoint()
            self.store.update(run_id, 'validating')
            financials = calculate(dossier['facts'], request.price)
            if not dossier['sector_supported']:
                financials['valuation']['available'] = False
                financials['valuation']['scenarios'] = {}
                financials['valuation']['sensitivity'] = []
            # Keep full normalized document text out of reports/model prompts; retain original snapshots on disk.
            report['dossier'] = {key: value for key, value in dossier.items() if key != 'documents'}
            report['dossier']['documents'] = [{k: v for k, v in doc.items() if k != 'text'} for doc in dossier['documents']]
            report['financials'] = financials
            report['limitations'] = list(dossier['warnings']) + financials['warnings'] + financials['valuation']['limitations']
            if sec and request.web_research:
                report['limitations'].append('Web excerpts are unverified context. Retrieval dates are not publication dates.')
            if request.mode == 'live' and self.settings.provider == 'groq':
                report['limitations'].append('Each reviewer sees selected metrics and short source passages. Full evidence is saved separately. A partial view cannot prove a disclosure is absent.')
            if request.price_date and (date.fromisoformat(utc_now()[:10]) - date.fromisoformat(request.price_date)).days > 7:
                report['limitations'].append('The manually supplied quote is more than seven days old.')
            report['limitations'].append('Research-only: no quote was supplied and no price attractiveness or investment decision is made.' if request.research_only else 'Quote is user-supplied and not independently verified.')
            report['limitations'].append('This report is not a historical point-in-time backtest.')
            parent_context = None
            if request.parent_id:
                parent = self.store.get(request.parent_id)['report']
                report['version'] = parent['version'] + 1
                parent_context = {'run_id': request.parent_id, 'decision': parent['decision'],
                                  'previous_question': parent['request']['question'], 'previous_lead': parent.get('lead')}
                event('client', 'Client follow-up routed to the lead and researcher. Fresh sources will be compared in a new report version.')
            questions = [request.question] if request.question else list(INITIAL_QUESTIONS)
            research_agent = ResearchAgent(model)
            all_excerpts = {}
            previous = None
            previous_specialists = {}
            retained_claims = []
            seen_questions = set()
            stop_reason = 'research_round_limit'
            coverage = dossier['coverage']
            prior_documents = set()
            for round_number in range(1, self.settings.max_rounds + 1):
                budget.checkpoint()
                self.store.update(run_id, 'researching', report)
                sources = {'round': round_number, 'questions': questions}
                if sec:
                    # The default broad prompt should seek recent earnings first.
                    topics = questions if round_number > 1 or request.question else []
                    before = len(dossier['warnings'])
                    if topics and all(annual_matches(q, dossier, financials) for q in topics):
                        sources['sec_note'] = 'Reusing annual data for the requested figures.'
                    else:
                        sources['sec_note'] = sec.expand(dossier, topics, event)
                    report['limitations'].extend(dossier['warnings'][before:])
                    event('researcher', sources['sec_note'])
                docs = dossier['documents']
                excerpts = research_agent.retrieve(docs, questions)
                if sec:
                    checks = check_evidence(questions, dossier, financials, excerpts)
                    sources['evidence_checks'] = checks
                    if request.web_research:
                        searches = search_gaps(dossier, model, self.store, questions, checks,
                            report['source_rounds'], event, initial=not topics)
                        sources['searches'] = searches
                        if any(search.get('document_ids') for search in searches):
                            excerpts = research_agent.retrieve(docs, questions)
                            for search in searches:
                                found = [e['id'] for e in excerpts if e['document_id'] in search.get('document_ids', [])]
                                checks[search['question_index']]['evidence_ids'].extend(found[:2])
                        if not searches:
                            sources['web_note'] = ('Checking filings first. Web research is reserved for specific questions.'
                                                   if not topics else 'Local evidence located. No web call was made.')
                    for check in checks:
                        if check['status'] == 'needs_search':
                            check['status'] = 'filings_only' if not request.web_research else 'awaiting_review'
                ids = [doc['id'] for doc in docs]
                sources['new_document_ids'] = [key for key in ids if key not in prior_documents]
                prior_documents.update(ids)
                report['source_rounds'].append(sources)
                report['dossier']['documents'] = [{k: v for k, v in doc.items() if k != 'text'} for doc in docs]
                if sec:
                    exhibits = sum(bool(doc.get('exhibit')) for doc in docs)
                    web = sum(doc.get('source_type') == 'Web excerpt' for doc in docs)
                    dossier['coverage'] = coverage + f' Added {exhibits} SEC exhibits and {web} web excerpts.'
                    report['dossier']['coverage'] = dossier['coverage']
                sources['passage_ids'] = [item['id'] for item in excerpts]
                # Put this round first even if a matching passage was seen in a prior round.
                prior = [item for key, item in all_excerpts.items() if key not in sources['passage_ids']]
                all_excerpts.update({item['id']: item for item in excerpts})
                report['excerpts'] = list(all_excerpts.values())
                self.store.update(run_id, 'researching', report)
                known_ids = {fact['id'] for fact in dossier['facts']} | {metric['id'] for metric in financials['metrics']} | set(all_excerpts)
                context = {'company': dossier['company'], 'ticker': request.ticker,
                    'reporting_currency': financials['currency'],
                    'demo': dossier['demo'], 'as_of': dossier['as_of'], 'mandate': request.mandate,
                    'research_only': request.research_only,
                    'question': request.question, 'questions_to_research': questions,
                    'round': round_number, 'last_round': round_number == self.settings.max_rounds,
                    'facts': dossier['facts'], 'financials': financials, 'excerpts': (excerpts + prior[-8:])[:24],
                    'coverage': dossier['coverage'], 'warnings': report['limitations'],
                    'previous_lead': previous, 'previous_report': parent_context}
                if sec:
                    context['evidence_checks'] = checks
                    if retained_claims:
                        context['earlier_findings'] = retained_claims[-6:]
                event('researcher', f'Research round {round_number}: retrieved {len(excerpts)} passages.', {'questions': questions})
                research = research_agent.run(context, known_ids)
                current = {'round': round_number, 'research': research, 'specialists': {}}
                if sec and previous_specialists:
                    refresh = relevant_specialists(questions)
                    carried = {k: v for k, v in previous_specialists.items() if k not in refresh}
                    current['specialists'].update(carried)
                    current['carried_specialists'] = list(carried)
                    context['specialists'] = carried
                    if carried:
                        event('orchestrator', 'Reused prior reviews for ' + ', '.join(carried) + '.')
                report['rounds'].append(current)
                event('researcher', research['summary'], {'report': research})
                context['research'] = research
                self.store.update(run_id, 'analyzing', report)
                def record_review(role, output):
                    if role in ('challenger', 'lead_analyst'):
                        self.store.update(run_id, 'challenging' if role == 'challenger' else 'analyzing', report)
                        current['challenger' if role == 'challenger' else 'lead'] = output
                    else:
                        current['specialists'][role] = output
                    event(role, output['summary'], {'report': output})
                # ADK SequentialAgent owns specialist → challenger → lead execution and shared state.
                model.review(context, known_ids, record_review)
                lead = current['lead']
                previous_specialists = current['specialists']
                for claim in research['claims']:
                    if claim not in retained_claims:
                        retained_claims.append(claim)
                context.update({'specialists': current['specialists'], 'challenger': current['challenger']})
                report['lead'] = lead
                report['decision'] = self.guard_decision(lead, dossier, financials, report)
                self.store.update(run_id, 'awaiting_research' if lead['questions'] else 'analyzing', report)
                if lead['recommendation'] == 'reject':
                    stop_reason = 'supported_rejection'
                    break
                followups = dispatch(lead) if sec or lead['questions'] else []
                if not followups:
                    stop_reason = 'no_further_questions'
                    break
                keys = {q.partition(' Acceptance criteria:')[0].strip().lower() for q in followups}
                if keys <= seen_questions:
                    report['guardrails'].append('Repeated research questions stopped the loop; evidence gaps remain open.')
                    stop_reason = 'repeated_questions'
                    break
                seen_questions |= keys
                questions = followups
                previous = lead
            report['stop_reason'] = stop_reason
            if report['lead']['questions']:
                report['limitations'].append('The final lead report contains unresolved research requests; stopping is not confirmation of the thesis.')
            self.store.update(run_id, 'presenting', report)
            # Preserve direct answers to the question alongside the decision and opposing case.
            client_ids = {identifier for output in (report['lead'], current['challenger'], current['research'])
                          for claim in output['claims'] for identifier in claim['evidence_ids']}
            prior_findings = [c for c in retained_claims if c not in current['research']['claims']][-3:]
            client_ids.update(key for claim in prior_findings for key in claim['evidence_ids'])
            client_context = {'company': dossier['company'], 'ticker': request.ticker,
                'reporting_currency': financials['currency'],
                'research_only': request.research_only, 'mandate': request.mandate, 'question': request.question,
                'lead': report['lead'], 'challenger': current['challenger'], 'research': current['research'],
                'earlier_findings': prior_findings, 'questions_to_research': [request.question] if request.question else list(INITIAL_QUESTIONS),
                'facts': [fact for fact in dossier['facts'] if fact['id'] in client_ids],
                'metrics': [{key: metric[key] for key in ('id', 'name', 'period_end', 'value', 'unit')}
                            for metric in financials['metrics'] if metric['id'] in client_ids],
                'excerpts': [excerpt for excerpt in all_excerpts.values() if excerpt['id'] in client_ids],
                'authoritative_decision': report['decision'],
                'guardrails': report['guardrails'], 'limitations': report['limitations']}
            client = Agent('client', model).run(client_context, client_ids or known_ids)
            report['client'] = client
            event('client', client['summary'], {'report': client})
            report['complete'] = report['decision'] != 'insufficient_evidence'
            report['usage'] = budget.usage()
            if model.citation_retry:
                report['usage']['citation_retry'] = model.citation_retry
                event('orchestrator', 'Retried a rejected empty citation once for ' + model.citation_retry + '.')
            report['usage']['model'] = model.name
            report['usage']['provider'] = report['provider']
            status = 'completed' if report['complete'] else 'incomplete'
            self.store.update(run_id, status, report)
            event('orchestrator', f'Finished with decision: {report["decision"]}.', {'stop_reason': stop_reason})
        except Exception as exc:
            budget_error = isinstance(exc, BudgetExceeded)
            report['complete'] = False
            report['decision'] = 'insufficient_evidence'
            report['usage'] = budget.usage()
            error = public_error(exc, self.settings.api_key, self.settings.provider)
            report['error'] = error
            report['guardrails'].append('Workflow did not finish. Partial findings must not be treated as a final investment decision.')
            status = 'incomplete' if budget_error else 'failed'
            self.store.update(run_id, status, report, error)
            event('orchestrator', error, {'status': status})
            logger.debug('Research run failed', exc_info=True)
        return self.store.get(run_id)

    @staticmethod
    def guard_decision(lead, dossier, financials, report):
        guards = report['guardrails']
        if not dossier['sector_supported']:
            guards.append('Unsupported financial/real-estate sector: specialist template required.')
            return 'insufficient_evidence'
        if not dossier['documents'] or not financials['history']:
            guards.append('Missing filing text or usable financial history.')
            return 'insufficient_evidence'
        if not dossier['demo'] and not any(doc.get('form') == dossier.get('annual_form', '10-K') for doc in dossier['documents']):
            guards.append('No readable annual report was ingested; a quarterly report alone is insufficient.')
            return 'insufficient_evidence'
        latest_period = financials['latest_period']
        if not latest_period or (date.fromisoformat(utc_now()[:10]) - date.fromisoformat(latest_period)).days > 550:
            guards.append('Annual financial history is missing or more than 550 days old.')
            return 'insufficient_evidence'
        if lead['recommendation'] == 'reject':
            return 'reject'
        if any(q['priority'] == 'critical' for q in lead['questions']):
            return 'insufficient_evidence'
        research_only = report['request'].get('research_only', False)
        if not financials['valuation']['available'] and not research_only:
            guards.append('Required valuation inputs are missing or invalid.')
            return 'insufficient_evidence'
        if lead['recommendation'] == 'insufficient_evidence' or lead['unresolved']:
            return 'insufficient_evidence'
        if research_only:
            guards.append('Fundamental research only; no share price, price comparison, or investment approval.')
            return 'research_only'
        if lead['recommendation'] in ('candidate', 'no_decision'):
            guards.append('Candidate approval is disabled until company-specific underwriting and capitalization are implemented.')
        guards.append('Research watchlist only: provisional valuation does not authorize an investment.')
        return 'watchlist'
