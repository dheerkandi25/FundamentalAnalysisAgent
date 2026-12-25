"""Portable Markdown reports alongside the complete machine-readable JSON record."""

import re


def markdown(report: dict) -> str:
    def plain(value):
        return re.sub(r'[\r\n]+', ' ', str(value)).replace('|', '\\|')

    request = report['request']
    if report.get('kind') == 'discovery':
        return discovery_markdown(report)
    dossier = report.get('dossier', {})
    currency = report.get('financials', {}).get('currency', dossier.get('currency', 'USD'))
    quote = 'Research-only: no share price supplied; no price-based investment conclusion.' if request.get('research_only') else f'Quote: USD {request["price"]:,.2f} as of {request["price_date"]} (user supplied).'
    lines = [f'# {plain(dossier.get("company", request["ticker"]))}', '',
        f'Decision: **{report["decision"]}** · Version {report["version"]}', '',
        f'Mode: {request["mode"]}. {quote}', '',
        f'Created: {report["created_at"]}', '',
        '> FICTIONAL DEMO — not real-company research.' if request['mode'] == 'demo' else '> Research workbench — provisional valuation; no investment approval.', '',
        '## Client explanation', '', report.get('client', {}).get('summary', 'Presentation unavailable.'), '',
        '## Lead assessment', '', report.get('lead', {}).get('summary', 'Analysis did not finish.'), '',
        '## Financial history', '', f'Amounts in {currency}, in whole units.', '',
        '| Period | Revenue | Net income | Operating cash flow | Capex | Free cash flow |',
        '| --- | ---: | ---: | ---: | ---: | ---: |']
    for row in report.get('financials', {}).get('history', []):
        values = [f'{row[key]:,.0f}' if key in row else 'Missing' for key in ('revenue', 'net_income', 'operating_cash_flow', 'capex', 'free_cash_flow')]
        lines.append('| ' + row['period_end'] + ' | ' + ' | '.join(values) + ' |')
    if report.get('fx'):
        fx = report['fx']
        lines += ['', f"Converted at {fx['rate']} USD per {fx['base']} for every period using the "
                  f"[ECB reference rate]({fx['source']}) for {fx['date']}. Source excerpts retain their original wording."]
    lines += ['', '## Illustrative valuation', '']
    valuation = report.get('financials', {}).get('valuation', {})
    lines += [valuation.get('method', 'Unavailable.'), '', '| Scenario | Value/share | Growth | Discount rate | Terminal growth |', '| --- | ---: | ---: | ---: | ---: |']
    for name, item in valuation.get('scenarios', {}).items():
        lines.append(f'| {name} | {currency} {item["value_per_share"]:.2f} | {item["growth"]:.0%} | {item["discount"]:.0%} | {item["terminal_growth"]:.0%} |')
    lines += ['', '## Agent reviews', '']
    if report.get('rounds'):
        current = report['rounds'][-1]
        for item in [current['research'], *current['specialists'].values(), current.get('challenger', {})]:
            if not item:
                continue
            lines += [f'### {item["role"]}', '', item['summary'], '']
            for claim in item['claims']:
                lines.append('- ' + plain(claim['text']) + ' [' + ', '.join(claim['evidence_ids']) + ']')
            for gap in item['unresolved']:
                lines.append('- Unresolved: ' + plain(gap))
            lines.append('')
    lines += ['## Open research requests', '']
    for question in report.get('lead', {}).get('questions', []):
        lines += [f'- **{question["priority"]}**: {plain(question["question"])}',
                  '  Acceptance criteria: ' + plain(question['acceptance_criteria'])]
    lines += ['', '## Thesis-breaking conditions', '']
    lines += ['- ' + plain(item) for item in report.get('lead', {}).get('thesis_breakers', [])]
    lines += ['', '## Limitations and guardrails', '']
    lines += ['- ' + plain(item) for item in dict.fromkeys(report.get('limitations', []) + report.get('guardrails', []))]
    if report.get('error'):
        lines += ['- Workflow error: ' + plain(report['error'])]
    if report.get('source_rounds'):
        lines += ['', '## Sources by research round', '']
        documents = {doc['id']: doc for doc in dossier.get('documents', [])}
        for batch in report['source_rounds']:
            lines += [f'### Round {batch["round"]}', '']
            for index, question in enumerate(batch['questions']):
                lines.append('- Question · ' + plain(question))
                for check in batch.get('evidence_checks', []):
                    if check['question_index'] == index:
                        lines.append('  - ' + check['status'].replace('_', ' ') + ' · ' + ', '.join(check['evidence_ids']))
                for search in batch.get('searches', []):
                    if search['question_index'] == index:
                        lines.append('  - ' + plain(search.get('web_query', 'Web search')) + ' · ' + plain(search['web_note']))
            for field in ('sec_note', 'web_query', 'web_note'):
                if batch.get(field):
                    lines.append('- ' + plain(batch[field]))
            for key in batch['new_document_ids']:
                doc = documents[key]
                date = ('retrieved ' + doc['retrieved_at'][:10]) if doc.get('retrieved_at') else 'filed ' + doc['filed']
                lines.append(f'- `{key}` · {plain(doc["source_type"])} · {date} · {doc["url"]}')
            lines.append('')
    lines += ['', '## Retrieved passages', '']
    for excerpt in report.get('excerpts', []):
        title, text = excerpt['title'], excerpt['text']
        if excerpt.get('source_type') == 'Web excerpt':
            # Treat third-party text as preformatted data in portable exports.
            title, text = 'Web excerpt', '    ' + plain(text)
        lines += [f'### {excerpt["id"]}', '', f'{title} — {excerpt["url"]}',
                  excerpt['location'], '', text, '']
    lines += ['## Financial fact lineage', '', '| Evidence ID | Metric | Period | Value | Unit | Filed | Source |',
              '| --- | --- | --- | ---: | --- | --- | --- |']
    for item in dossier.get('facts', []):
        lines.append('| ' + ' | '.join(plain(item[key]) for key in ('id', 'metric', 'period_end', 'value', 'unit', 'filed', 'url')) + ' |')
    lines += ['', '## Usage', '', str(report.get('usage', {})), '']
    return '\n'.join(lines)


def discovery_markdown(report: dict) -> str:
    lines = ['# Company discovery', '', report['request']['description'], '',
             f'Mode: {report["request"]["mode"]}', '', report.get('summary', ''), '',
             '> FICTIONAL DEMO — fixed invented fixture, not a real company search.' if report['request']['mode'] == 'demo' else '> Research candidates only; matching is a hypothesis, not an investment recommendation.', '',
             '## Research criteria', '']
    lines += ['- ' + item for item in report.get('criteria', [])]
    children = {child['ticker']: child for child in report.get('children', [])}
    for candidate in report.get('candidates', []):
        child = children.get(candidate['ticker'], {})
        lines += ['', f'## {candidate["ticker"]} — {candidate["company"]}', '',
            candidate['reason'], '', 'Discovery evidence: ' + ', '.join(candidate['evidence_ids']), '',
            'Unverified at selection: ' + '; '.join(candidate['unverified_criteria']), '',
            f'Company research status: {child.get("status", "not started")}', '', child.get('summary', ''), '',
            'Company report ID: ' + child.get('run_id', 'None')]
    lines += ['', '## Grounded discovery evidence', '']
    for item in report.get('evidence', []):
        lines += [f'### {item["id"]}', '', item['text'], '', 'Sources: ' + ', '.join(item['source_ids']), '']
    for item in report.get('sources', []):
        lines.append(f'- {item["id"]}: {item["title"]} — {item["url"]}')
    lines += ['', '## Limitations', ''] + ['- ' + item for item in report.get('limitations', [])]
    if report.get('error'):
        lines += ['', 'Workflow error: ' + report['error']]
    lines += ['', '## Usage (shared across discovery and child reports)', '', str(report.get('usage', {})), '']
    return '\n'.join(lines)
