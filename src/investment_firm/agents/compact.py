"""Compact Groq prompt views; full evidence and reports remain in the run store."""

import re


# The full data set stays available to retrieval. Send only the rows each reviewer uses.
ROLE_FACTS = {
    'business_quality': {'revenue', 'operating_income', 'net_income', 'capex'},
    'financial_health': None,
    'valuation': {'revenue', 'operating_cash_flow', 'capex', 'stock_compensation', 'diluted_shares'},
    'researcher': {'revenue', 'net_income', 'operating_cash_flow', 'capex', 'cash', 'long_term_debt'},
    'challenger': {'revenue', 'net_income', 'cash', 'current_debt', 'long_term_debt', 'capex'},
    'lead_analyst': {'revenue', 'net_income', 'operating_cash_flow', 'capex', 'cash', 'long_term_debt'},
}


def for_role(context, role):
    """Preserve the mandate and active questions, including numbers requested outside the role."""
    payload = dict(context)
    if role not in ROLE_FACTS:
        return payload
    asked = ' '.join(context.get('questions_to_research') or []).lower()
    selected = ROLE_FACTS[role]
    requested = {eid for check in context.get('evidence_checks', []) for eid in check['evidence_ids']}
    if selected and 'facts' in payload:
        payload['facts'] = [f for f in payload['facts'] if f['metric'] in selected or f['id'] in requested
                            or any(word in asked for word in f['metric'].split('_') if len(word) > 3)]
    if 'financials' in payload:
        data = context['financials']
        payload['financials'] = {k: data[k] for k in ('latest_period', 'metrics') if k in data}
        if role in ('valuation', 'lead_analyst', 'challenger') and 'valuation' in data:
            payload['financials']['valuation'] = {k: v for k, v in data['valuation'].items()
                if k in ('available', 'method', 'missing', 'cash_flow', 'shares', 'scenarios', 'period_end')}
    if role != 'lead_analyst':
        payload.pop('previous_lead', None)  # Active questions and criteria are dispatched separately.
    if role in ('financial_health', 'business_quality', 'valuation'):
        payload.pop('previous_report', None)
        payload.pop('earlier_findings', None)
        payload.pop('evidence_checks', None)
    if payload.get('warnings'):
        # Restatement notices for periods outside this view remain in the saved record.
        periods = {f['period_end'] for f in payload.get('facts', [])}
        payload['warnings'] = [w for w in payload['warnings']
            if (': differing disclosures' not in w or any(day in w for day in periods))
            and not w.startswith(('Groq agents review', 'Each reviewer sees selected', 'Research-only:'))]
    if role not in ('valuation', 'lead_analyst', 'challenger') and payload.get('warnings'):
        model_notes = set(context.get('financials', {}).get('valuation', {}).get('limitations', []))
        payload['warnings'] = [w for w in payload['warnings'] if w not in model_notes]
    return payload


def replace_ids(value, mapping):
    if isinstance(value, dict):
        return {key: replace_ids(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [replace_ids(item, mapping) for item in value]
    if isinstance(value, str):
        return mapping.get(value, value)
    return value


def shortened(text, limit):
    text = str(text or '')
    return text if len(text) <= limit else text[:limit].rsplit(' ', 1)[0] + ' [truncated]'


def report_view(report, claim_count=2):
    if not report:
        return report
    return {
        'summary': shortened(report.get('summary'), 220),
        'claims': [{'text': shortened(claim['text'], 160), 'evidence_ids': claim['evidence_ids']}
                   for claim in report.get('claims', [])[:claim_count]],
        'questions': report.get('questions', []),
        'unresolved': report.get('unresolved', []),
        'recommendation': report.get('recommendation'),
        'thesis_breakers': report.get('thesis_breakers', []),
    }


def review_digest(report, claim_count):
    """Only the lead dispatches work. Preserve specialist concerns without duplicate task metadata."""
    view = report_view(report, claim_count)
    if not view:
        return view
    view['questions'] = [{'question': item['question'], 'priority': item.get('priority')}
                         for item in view['questions']]
    return {k: v for k, v in view.items() if v and k != 'recommendation'}


def compact_context(context, aliases, periods=3, passage_count=4, passage_chars=450, claim_count=2):
    """Remove repeated provenance, not numeric precision; expose the coverage cuts."""
    payload = dict(context)
    if 'warnings' in payload:
        differing = {}
        other = []
        for warning in payload['warnings']:
            match = re.fullmatch(r'(\w+) (\d{4}-\d{2}-\d{2}): differing disclosures; latest filed value selected\. Inspect restatements\.', warning)
            if match:
                differing.setdefault(match[1], []).append(match[2])
            elif warning not in other:
                other.append(warning)
        payload['warnings'] = {'differing_disclosures_latest_filed_selected_inspect_restatements': differing, 'other': other}
    facts = payload.get('facts')
    requested = {eid for check in context.get('evidence_checks', []) if check['status'] == 'annual_data'
                 for eid in check['evidence_ids']}
    def chosen(rows):
        recent = sorted(rows, key=lambda r: r['period_end'])[-periods:]
        return [r for r in rows if r['id'] in requested and r not in recent] + recent

    if facts is not None:
        series = {}
        for fact in facts:
            series.setdefault(fact['metric'], []).append(fact)
        payload['facts'] = {
            'columns': ['evidence_id', 'period_end', 'value', 'filed'],
            'annual_series': {metric: {
                'unit': rows[0]['unit'],
                'rows': [[row['id'], row['period_end'], row['value'], row['filed']]
                         for row in chosen(rows)],
            } for metric, rows in series.items()},
        }
    financials = payload.get('financials')
    if financials is not None:
        # Facts already contain annual figures. Do not send the same history twice.
        payload['financials'] = {key: value for key, value in financials.items()
                                 if key not in ('history', 'metrics')}
        metric_periods = sorted({row['period_end'] for row in financials.get('metrics', [])})[-periods:]
        payload['financials']['metrics'] = {
            'columns': ['evidence_id', 'name', 'period_end', 'value', 'unit'],
            'rows': [[row['id'], row['name'], row['period_end'], row['value'], row['unit']]
                     for row in financials.get('metrics', []) if row['period_end'] in metric_periods or row['id'] in requested],
        }
        valuation = dict(payload['financials'].get('valuation', {}))
        valuation.pop('sensitivity', None)
        if valuation.get('limitations') and set(valuation['limitations']) <= set(context.get('warnings', [])):
            valuation.pop('limitations')
        if valuation:
            payload['financials']['valuation'] = valuation
    if 'excerpts' in payload:
        payload['excerpts'] = [{key: value for key, value in item.items()
                                if key in ('id', 'title', 'filed', 'retrieved_at')} |
                               {'text': shortened(item['text'], passage_chars)}
                               for item in payload['excerpts'][:passage_count]]
    if payload.get('evidence_checks'):
        shown = requested | {item['id'] for item in payload.get('excerpts', [])}
        payload['evidence_checks'] = [{**check, 'evidence_ids': [eid for eid in check['evidence_ids'] if eid in shown]}
                                      for check in payload['evidence_checks']]
    for key in ('research', 'challenger', 'previous_lead'):
        if payload.get(key):
            if key == 'previous_lead':
                payload[key] = report_view(payload[key], claim_count)
            else:
                payload[key] = review_digest(payload[key], max(3, claim_count) if key == 'research' else claim_count)
    if payload.get('previous_lead') and payload.get('questions_to_research'):
        # Each dispatched question already includes the lead's full acceptance
        # criteria. Reference the original instead of paying for it twice.
        dispatched = payload['questions_to_research']
        questions = []
        for question in payload['previous_lead']['questions']:
            full = question['question'] + ' Acceptance criteria: ' + question.get('acceptance_criteria', '')
            if full in dispatched:
                questions.append({'question_index_zero_based': dispatched.index(full),
                                  'priority': question.get('priority'), 'reason': question.get('reason')})
            else:
                questions.append(question)
        payload['previous_lead']['questions'] = questions
    if payload.get('previous_report'):
        payload['previous_report'] = dict(payload['previous_report'])
        payload['previous_report']['previous_lead'] = report_view(payload['previous_report'].get('previous_lead'), claim_count)
    if 'specialists' in payload:
        payload['specialists'] = {role: review_digest(report, claim_count) for role, report in payload['specialists'].items()}
    payload['prompt_coverage'] = (
        f'Latest {periods} periods per series, up to {passage_count} previews of {passage_chars} characters, '
        f'{claim_count} claims per review. Full history, lineage and sensitivity are saved separately. '
        'Do not claim to have reviewed omitted text. Request evidence for material gaps. Cite supplied ID aliases.'
    )
    return replace_ids(payload, aliases)


def estimated_tokens(text):
    # The pinned LiteLLM package bundles this tokenizer: no Hugging Face lookup
    # or tokenizer download. It is an estimate, not Groq's billing tokenizer.
    from litellm.litellm_core_utils.default_encoding import encoding
    return len(encoding.encode_ordinary(text))


def fit_context(context, aliases, render, schema_text, token_limit, role=None):
    """Fit a disclosed view; never trim the client mandate or critical questions."""
    views = (
        (3, 4, 450, 2), (2, 4, 350, 1), (2, 2, 350, 1),
        (1, 3, 300, 1), (1, 2, 250, 1), (1, 1, 250, 1),
        (1, 3, 300, 0), (1, 1, 250, 0),
    )
    if role:
        periods = 3 if role in ('researcher', 'financial_health') else 2
        passages = 4 if role in ('researcher', 'lead_analyst') else 2
        views = ((periods, passages, 320, 1), (2, passages, 280, 1), *views[3:])
    for periods, passages, characters, claims in views:
        payload = compact_context(context, aliases, periods, passages, characters, claims)
        text = render(payload)
        if estimated_tokens(text + schema_text) <= token_limit:
            return text
    raise ValueError('Groq prompt cannot fit GROQ_PROMPT_TOKEN_BUDGET while preserving the client request and unresolved questions. Narrow the request or increase this setting only if your account quota supports it. No demo fallback was used.')
