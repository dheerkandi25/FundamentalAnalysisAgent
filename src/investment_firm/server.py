"""Loopback-only web server with a single background research worker."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlparse

from .companies import CompanyLookup, DirectoryUnavailable
from .models import DiscoveryRequest, ResearchRequest
from .discovery import DiscoveryWorkflow
from .reporting import markdown
from .usd import RateUnavailable, ReferenceRates, usd_view
from .workflow import Workflow

STATIC = Path(__file__).parent / 'static'


def create_server(settings, store, port: int = 8000):
    rates = ReferenceRates(store.root)
    companies = CompanyLookup(settings, store)
    workflow = Workflow(settings, store)
    discovery = DiscoveryWorkflow(settings, store)
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='research')

    class Handler(BaseHTTPRequestHandler):
        server_version = 'FundamentalWorkbench/0.1'

        def log_message(self, format, *args):
            # Avoid logging client questions or request bodies.
            pass

        def send(self, code, body, content_type='application/json', filename=None, policy=None):
            if not isinstance(body, bytes):
                body = json.dumps(body, allow_nan=False).encode()
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', policy or "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
            if filename:
                self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(body)

        def valid_origin(self):
            hosts = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            if self.headers.get('Host') not in hosts:
                self.send(403, {'error': 'Only local Host headers are accepted.'})
                return False
            origin = self.headers.get('Origin')
            if origin and origin not in {f'http://{host}' for host in hosts}:
                self.send(403, {'error': 'Cross-origin requests are not accepted.'})
                return False
            return True

        def do_GET(self):
            if not self.valid_origin():
                return
            path = urlparse(self.path).path
            try:
                assets = {'/': ('index.html', 'text/html; charset=utf-8'),
                          '/app.js': ('app.js', 'application/javascript'),
                          '/charts.js': ('charts.js', 'application/javascript'),
                          '/style.css': ('style.css', 'text/css')}
                if path in assets:
                    filename, mime = assets[path]
                    return self.send(200, (STATIC / filename).read_bytes(), mime)
                if path == '/api/config':
                    live_error = None
                    try:
                        settings.require_live()
                    except ValueError as exc:
                        live_error = str(exc)
                    return self.send(200, {'live_ready': live_error is None, 'live_error': live_error,
                        'default_mode': 'live',
                        'max_company_searches': settings.max_company_searches,
                        'model': settings.model, 'provider': settings.provider,
                        'provider_label': {'openrouter': 'OpenRouter', 'groq': 'Groq', 'gemini': 'Gemini'}[settings.provider],
                        'max_rounds': settings.max_rounds, 'version': '0.4.0', 'discovery_enabled': True})
                if path == '/api/runs':
                    live_only = parse_qs(urlparse(self.path).query).get('mode') == ['live']
                    return self.send(200, {'runs': store.list(live_only=live_only)})
                match = re.fullmatch(r'/api/runs/([a-f0-9]{32})(?:/(report\.md|report\.json|search-widget|sources/([a-f0-9]{64})))?', path)
                if match:
                    run = store.get(match[1])
                    action = match[2]
                    if action and not run['report']:
                        return self.send(409, {'error': 'Report is not available yet.'})
                    if action in (None, 'report.md', 'report.json') and parse_qs(urlparse(self.path).query).get('currency') == ['USD']:
                        run = usd_view(run, rates)
                        if run['request'].get('kind') == 'discovery' and run.get('report'):
                            for child in run['report'].get('children', []):
                                if not child.get('summary'):
                                    continue
                                company = usd_view(store.get(child['run_id']), rates)['report'] or {}
                                if company.get('fx'):
                                    child['fx'] = company['fx']
                                    child['summary'] = (company.get('client', {}).get('summary')
                                                        or company.get('lead', {}).get('summary') or child['summary'])
                    if action == 'report.md':
                        return self.send(200, markdown(run['report']).encode(), 'text/markdown; charset=utf-8', f'{match[1]}.md')
                    if action == 'report.json':
                        return self.send(200, json.dumps(run['report'], indent=2, allow_nan=False).encode(), 'application/json', f'{match[1]}.json')
                    if action == 'search-widget':
                        html = run['report'].get('search_widget', '')
                        return self.send(200, html.encode(), 'text/html; charset=utf-8', policy="default-src 'none'; style-src 'unsafe-inline'; img-src https: data:; base-uri 'none'; frame-ancestors 'self'; sandbox allow-popups allow-popups-to-escape-sandbox")
                    if match[3]:
                        snapshots = run['report'].get('dossier', {}).get('snapshots', []) + run['report'].get('snapshots', [])
                        allowed = {item['sha256'] for item in snapshots}
                        if match[3] not in allowed:
                            return self.send(404, {'error': 'Source not linked to this run.'})
                        return self.send(200, (store.root / 'sources' / match[3]).read_bytes(), 'application/octet-stream', f'{match[3]}.source')
                    return self.send(200, run)
                return self.send(404, {'error': 'Not found.'})
            except RateUnavailable as exc:
                return self.send(503, {'error': str(exc)})
            except KeyError:
                return self.send(404, {'error': 'Research run not found.'})

        def do_POST(self):
            if not self.valid_origin():
                return
            try:
                if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                    return self.send(415, {'error': 'Use Content-Type: application/json.'})
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 16000:
                    return self.send(413, {'error': 'Request body must contain 1–16000 bytes.'})
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError('Request must be a JSON object.')
                path = urlparse(self.path).path
                if path == '/api/companies/lookup':
                    if set(data) != {'company'}:
                        raise ValueError('Company lookup accepts only a company name or ticker in company.')
                    return self.send(200, companies.search(data['company']))
                followup = re.fullmatch(r'/api/runs/([a-f0-9]{32})/followup', path)
                if followup:
                    if set(data) - {'question', 'mandate', 'price', 'price_date', 'web_research'}:
                        raise ValueError('Follow-up accepts question, mandate, price, price_date and web_research only.')
                    if not isinstance(data.get('question'), str) or not data['question'].strip():
                        raise ValueError('Follow-up requires a question.')
                    parent = store.get(followup[1])
                    if parent['request'].get('kind') == 'discovery':
                        raise ValueError('Open a company report to ask a company follow-up, or start a new discovery description.')
                    values = parent['request'] | data | {'parent_id': followup[1]}
                elif path == '/api/runs':
                    values = data
                    if 'company' in values:
                        if values.get('mode') != 'live' or 'ticker' in values or 'kind' in values:
                            raise ValueError('For a live company report, supply either company or ticker.')
                        result = companies.search(values.pop('company'))
                        if not result['match']:
                            message = ('Choose a matching SEC listing.' if result['choices']
                                       else 'No SEC match. Check the spelling or use the legal company name.')
                            return self.send(400, {'error': message, **result})
                        values['ticker'] = result['match']['ticker']
                else:
                    return self.send(404, {'error': 'Not found.'})
                # Keep the single-worker queue bounded; local use only, no unbounded billable backlog.
                if sum(run['status'] not in ('completed', 'incomplete', 'failed', 'interrupted') for run in store.list()) >= 5:
                    return self.send(429, {'error': 'Five research runs are already active or queued. Wait for completion.'})
                if values.get('kind') == 'discovery':
                    request = DiscoveryRequest.parse(values)
                    run_id = discovery.submit(request)
                    pool.submit(discovery.execute, run_id)
                else:
                    request = ResearchRequest.parse(values)
                    run_id = workflow.submit(request)
                    pool.submit(workflow.execute, run_id)
                return self.send(202, {'id': run_id, 'status': 'queued'})
            except DirectoryUnavailable as exc:
                return self.send(503, {'error': str(exc)})
            except KeyError:
                return self.send(404, {'error': 'Parent research run not found.'})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                return self.send(400, {'error': str(exc)})

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.worker_pool = pool
    return server


def serve(settings, store, port=8000):
    store.recover_interrupted()
    server = create_server(settings, store, port)
    print(f'Fundamental Workbench: http://127.0.0.1:{server.server_port}', flush=True)
    print(f'Dashboard research uses {settings.provider} through Google ADK.', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nStopping; waiting for any active research task to finish.', flush=True)
    finally:
        server.server_close()
        server.worker_pool.shutdown(wait=True, cancel_futures=True)
