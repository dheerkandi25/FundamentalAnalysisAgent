"""Choose incremental SEC disclosures and read exhibit links within one filing."""

from html.parser import HTMLParser
import re
from urllib.parse import urljoin


def next_filing(recent, dossier, questions, visited):
    """Choose one unvisited current report, favoring item numbers relevant to the lead."""
    domestic = dossier['annual_form'] == '10-K'
    target = '8-K' if domestic else '6-K'
    topic = ' '.join(questions).lower()
    items = set()
    for pattern, codes in (
        ('debt|maturit|financ(ing|e agreement)|credit|liquidity|covenant', {'1.01', '2.03', '2.04'}),
        ('compensation|incentive|director|executive|governance', {'5.02', '5.07'}),
        ('acquisition|merger|divest|impairment|restructur', {'2.01', '2.05', '2.06'}),
        ('audit|restatement|internal control', {'4.01', '4.02'}),
    ):
        if re.search(pattern, topic):
            items.update(codes)
    choices = []
    rows = zip(*(recent.get(key, []) for key in ('form', 'filingDate', 'accessionNumber', 'primaryDocument')))
    for i, (form, filed, accession, primary) in enumerate(rows):
        if form != target or not filed or filed > dossier['as_of'][:10] or accession in visited:
            continue
        if not re.fullmatch(r'\d{10}-\d{2}-\d{6}', accession):
            continue
        codes = set(re.findall(r'\d\.\d\d', recent['items'][i] or '')) if i < len(recent.get('items', [])) else set()
        if domestic:
            priority = 3 if codes & items else 2 if '2.02' in codes else 1
        else:
            description = recent['primaryDocDescription'][i] if i < len(recent.get('primaryDocDescription', [])) else ''
            title = (primary + ' ' + (description or '')).lower()
            priority = 2 if re.search('quarter|result|earning|interim', title) else 1
            if '5.02' in items and re.search('agm|meeting|vote|director', title):
                priority = 3
        choices.append((priority, filed, accession, form, primary))
    return max(choices)[1:] if choices else None


class ExhibitIndex(HTMLParser):
    """Parse EDGAR document rows. Never follow an arbitrary link from filing HTML."""

    def __init__(self, directory):
        super().__init__()
        self.directory = directory
        self.exhibits = {}
        self.cells = []
        self.href = ''
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.cells, self.href = [], ''
        elif tag == 'td':
            self.cells.append('')
            self.in_cell = True
        elif tag == 'a' and len(self.cells) == 3:
            self.href = dict(attrs).get('href') or ''

    def handle_data(self, data):
        if self.in_cell and self.cells:
            self.cells[-1] += data

    def handle_endtag(self, tag):
        if tag == 'td':
            self.in_cell = False
        if tag != 'tr' or len(self.cells) < 4:
            return
        kind = self.cells[3].strip().upper()
        if not re.fullmatch(r'EX-99(?:\.\d+)?', kind):
            return
        # Only fetch plain HTML files in this issuer's accession directory.
        filename = self.cells[2].strip()
        if not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*\.html?', filename, re.I):
            return
        url = self.directory + filename
        if urljoin(self.directory, self.href) == url:
            self.exhibits[url] = kind
