"""Resolve company names against SEC listings before starting a paid investigation."""

import re
import threading
import time
import unicodedata

from .providers.sec import DIRECTORY_URL, SECProvider

# These are extra name suggestions only. Every offered symbol still comes from the SEC.
_RELATED_NAMES = {'google': 'alphabet', 'facebook': 'meta platforms'}


def _key(name):
    text = unicodedata.normalize('NFKD', name.casefold())
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r'\s*/(?:[a-z]{2}|new)/?$', '', text.strip())
    text = re.sub(r'\.com\b', ' com', text)
    return ' '.join(re.findall(r'[a-z0-9]+', text.replace('.', '').replace("'", '').replace('&', ' and ')))


def _short(name):
    words = name.split()
    while len(words) > 1 and words[-1] in {
            'inc', 'incorporated', 'corporation', 'corp', 'company', 'co', 'ltd', 'limited',
            'plc', 'sa', 'nv', 'ag', 'com', 'the'}:
        words.pop()
    if len(words) > 1 and words[0] == 'the':
        words.pop(0)
    return ' '.join(words)


def _target(query):
    return re.sub(r'^(?:(?:can|could|would) you )?(?:please )?'
                  r'(?:do research on|research(?: on)?|analy[sz]e|investigate)\s+',
                  '', query.strip(), flags=re.I).strip().rstrip('?!').strip()


class CompanyIndex:
    def __init__(self, directory):
        self.rows = []
        for entry in directory.values():
            key = _key(entry['title'])
            self.rows.append((entry, key, _short(key)))

    def match(self, query, *, suggest=False):
        """Return one verified identity or a set of candidates requiring user selection."""
        target = _target(query)
        key = _key(target)
        if not key:
            return None, []
        short = _short(key)
        symbol = target.removeprefix('$').upper().rstrip('.').replace('.', '-')
        symbols, legal, names, starts, contains, related = [], [], [], [], [], []
        for row, full, simple in self.rows:
            if row['ticker'].upper().replace('.', '-') == symbol:
                symbols.append(row)
            if full == key:
                legal.append(row)
            elif simple == short:
                names.append(row)
            elif suggest and len(key) >= 2:
                if simple == _RELATED_NAMES.get(short):
                    related.append(row)
                elif full.startswith(key) or simple.startswith(key):
                    starts.append(row)
                elif len(key) >= 3 and ' ' + key in full:
                    contains.append(row)
        matches = legal or names
        if len(symbols) == 1:
            if target.startswith('$') or all(row['cik_str'] == symbols[0]['cik_str'] for row in matches):
                return symbols[0], []
            # A company name can also be another issuer's ticker.
            return None, matches + symbols
        if len(matches) == 1:
            return matches[0], []
        if matches:
            named = [row for row in matches if row['ticker'].casefold() in key.split()]
            if len({row['cik_str'] for row in matches}) == 1 and len(named) == 1:
                return named[0], []
        return None, matches or symbols or related + starts + contains


def requested_company(description, directory):
    """A broad description must never auto-select a partial listing."""
    entry, ambiguous = CompanyIndex(directory).match(description)
    if ambiguous:
        raise ValueError('Multiple SEC listings match. Use Research a company to choose the listing.')
    return entry


class DirectoryUnavailable(RuntimeError):
    """No usable SEC directory could be loaded for the company picker."""


class CompanyLookup:
    """Share one recent index across keystrokes. The query never leaves the local app."""

    def __init__(self, settings, store):
        self.settings = settings
        self.store = store
        self.lock = threading.Lock()
        self.index = None
        self.expires = 0

    def search(self, query):
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 160:
            raise ValueError('Enter a company name of up to 160 characters.')
        self.settings.require_live()
        with self.lock:
            if self.index is None or time.monotonic() >= self.expires:
                try:
                    data = SECProvider(self.settings, self.store).fetch(DIRECTORY_URL)
                    index = CompanyIndex(data)
                    if not index.rows:
                        raise ValueError('Empty SEC directory.')
                except (OSError, ValueError, RuntimeError, KeyError, AttributeError, TypeError) as exc:
                    raise DirectoryUnavailable('Could not load the SEC company directory. Check SEC access and try again.') from exc
                self.index = index
                self.expires = time.monotonic() + 3600
        entry, choices = self.index.match(query, suggest=True)

        def public(row):
            return {'company': row['title'], 'ticker': row['ticker'], 'cik': str(row['cik_str']).zfill(10)}

        return {'match': public(entry) if entry else None,
                'choices': [public(row) for row in choices[:8]], 'more': len(choices) > 8}
