"""CLI entry points for the dashboard, research, follow-ups and report export."""

import argparse
import json
from pathlib import Path
import sys

from .config import Settings
from .models import DiscoveryRequest, ResearchRequest
from .discovery import DiscoveryWorkflow
from .reporting import markdown
from .storage import Store
from .workflow import Workflow


def main(argv=None):
    parser = argparse.ArgumentParser(description='Evidence-backed fundamental research workbench')
    commands = parser.add_subparsers(dest='command', required=True)
    serve_parser = commands.add_parser('serve', help='Open the local dashboard server')
    serve_parser.add_argument('--port', type=int, default=8000)
    analyze = commands.add_parser('analyze', help='Research one company synchronously')
    analyze.add_argument('ticker', nargs='?', default='ACME')
    analyze.add_argument('--mode', choices=['demo', 'live'], default='demo')
    analyze.add_argument('--price', type=float)
    analyze.add_argument('--price-date')
    analyze.add_argument('--mandate', default='Long-term fundamental research; no portfolio sizing.')
    analyze.add_argument('--question', default='')
    analyze.add_argument('--research-only', action='store_true', help='Research fundamentals without a share price')
    discover = commands.add_parser('discover', help='Describe the types of companies to find and research')
    discover.add_argument('description')
    discover.add_argument('--mode', choices=['demo', 'live'], default='demo')
    discover.add_argument('--max-companies', type=int, default=2)
    followup = commands.add_parser('followup', help='Route a question through a new linked research run')
    followup.add_argument('run_id')
    followup.add_argument('question')
    followup.add_argument('--price', type=float)
    followup.add_argument('--price-date')
    for command in (analyze, discover, followup):
        command.add_argument('--web-research', action=argparse.BooleanOptionalAction, default=None,
                             help='Look up missing public evidence on demand with live Groq or OpenRouter')
    commands.add_parser('runs', help='List recent runs')
    show = commands.add_parser('show', help='Inspect or export a saved run')
    show.add_argument('run_id')
    show.add_argument('--format', choices=['json', 'markdown'], default='markdown')
    show.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    try:
        settings = Settings.from_env()
        store = Store(settings.data_dir)
        if args.command == 'serve':
            from .server import serve
            serve(settings, store, args.port)
            return
        if args.command == 'runs':
            for run in store.list():
                print(f'{run["id"]}  {run["status"]:12}  {run["request"].get("ticker", "Discovery")}  {run["created"]}')
            return
        if args.command == 'show':
            run = store.get(args.run_id)
            if not run['report']:
                raise ValueError('Report is not available yet.')
            text = json.dumps(run, indent=2, allow_nan=False) if args.format == 'json' else markdown(run['report'])
            if args.output:
                args.output.write_text(text)
                print(f'Exported {args.output}')
            else:
                print(text)
            return
        if args.command == 'discover':
            request = DiscoveryRequest.parse({'description': args.description, 'mode': args.mode,
                'max_companies': args.max_companies, 'web_research': bool(args.web_research)})
            discovery = DiscoveryWorkflow(settings, store)
            run_id = discovery.submit(request)
            print(f'Discovery run: {run_id}', flush=True)
            result = discovery.execute(run_id)
            print(f'Status: {result["status"]}')
            print(result['report'].get('summary') or result.get('error') or '')
            for child in result['report'].get('children', []):
                print(f'{child["ticker"]}: {child["status"]} — {child["run_id"]}')
            if result['status'] != 'completed':
                sys.exit(2)
            return
        if args.command == 'followup':
            parent = store.get(args.run_id)
            values = parent['request'] | {'question': args.question, 'parent_id': args.run_id}
        else:
            values = {'ticker': args.ticker, 'mode': args.mode, 'mandate': args.mandate, 'question': args.question}
            if args.research_only:
                values['research_only'] = True
        if args.web_research is not None:
            values['web_research'] = args.web_research
        if args.price is not None:
            values['price'] = args.price
        if args.price_date:
            values['price_date'] = args.price_date
        request = ResearchRequest.parse(values)
        workflow = Workflow(settings, store)
        run_id = workflow.submit(request)
        print(f'Research run: {run_id}', flush=True)
        result = workflow.execute(run_id)
        print(f'Status: {result["status"]}; decision: {result["report"]["decision"]}')
        print(result['report'].get('client', {}).get('summary', result.get('error') or ''))
        print(f'Inspect: python3 -m investment_firm show {run_id}')
        if result['status'] in ('failed', 'incomplete'):
            sys.exit(2)
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f'Error: {exc}\n')
