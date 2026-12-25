"""Input contracts and small schema validator for structured agent outputs."""

from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
import math
import re
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class ResearchRequest:
    ticker: str = 'ACME'
    mode: str = 'demo'
    price: float | None = 25.0
    price_date: str = ''
    mandate: str = 'Long-term fundamental research; no portfolio sizing.'
    question: str = ''
    parent_id: str | None = None
    research_only: bool = False
    discovery_id: str | None = None
    web_research: bool = False

    @classmethod
    def parse(cls, data: dict) -> 'ResearchRequest':
        if not isinstance(data, dict):
            raise ValueError('Request must be a JSON object.')
        allowed = set(cls.__dataclass_fields__)
        if set(data) - allowed:
            raise ValueError('Unknown request fields: ' + ', '.join(sorted(set(data) - allowed)))
        values = asdict(cls()) | data
        for key in ('ticker', 'mode', 'price_date', 'mandate', 'question'):
            if not isinstance(values[key], str):
                raise ValueError(f'{key} must be text.')
        values['ticker'] = values['ticker'].strip().upper()
        if not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}', values['ticker']):
            raise ValueError('Use a US ticker containing up to 10 letters, digits, dots or hyphens.')
        if values['mode'] not in ('demo', 'live'):
            raise ValueError('mode must be demo or live.')
        if not isinstance(values['research_only'], bool):
            raise ValueError('research_only must be true or false.')
        if not isinstance(values['web_research'], bool):
            raise ValueError('web_research must be true or false.')
        if values['research_only']:
            if data.get('price') is not None:
                raise ValueError('Research-only requests omit price; no quote is needed.')
            values['price'] = None
            values['price_date'] = ''
        if values['mode'] == 'live' and 'price' not in data and not values['research_only']:
            raise ValueError('Live mode requires an explicitly supplied USD price.')
        if values['mode'] == 'demo' and values['ticker'] != 'ACME':
            raise ValueError('Demo mode supports only ACME, a fictional company. Use live mode for real tickers.')
        if isinstance(values['price'], bool):
            raise ValueError('price must be a positive USD amount.')
        if not values['research_only']:
            try:
                values['price'] = float(values['price'])
            except (ValueError, TypeError):
                raise ValueError('price must be a positive USD amount.') from None
            if not math.isfinite(values['price']) or not 0 < values['price'] <= 1e9:
                raise ValueError('price must be finite and between 0 and 1 billion USD.')
        today = datetime.now(timezone.utc).date()
        if not values['price_date'] and not values['research_only']:
            if values['mode'] == 'live':
                raise ValueError('Live mode requires price_date (YYYY-MM-DD) for your manually supplied quote.')
            values['price_date'] = today.isoformat()
        if not values['research_only']:
            try:
                quoted = date.fromisoformat(values['price_date'])
            except ValueError:
                raise ValueError('price_date must be YYYY-MM-DD.') from None
            if quoted > today:
                raise ValueError('price_date cannot be in the future.')
        if len(values['mandate']) > 4000 or len(values['question']) > 2000:
            raise ValueError('Mandate is limited to 4000 characters and question to 2000.')
        if values['parent_id'] is not None and not re.fullmatch(r'[a-f0-9]{32}', str(values['parent_id'])):
            raise ValueError('Invalid parent_id.')
        if values['discovery_id'] is not None and not re.fullmatch(r'[a-f0-9]{32}', str(values['discovery_id'])):
            raise ValueError('Invalid discovery_id.')
        return cls(**values)


@dataclass(frozen=True)
class DiscoveryRequest:
    description: str
    mode: str = 'demo'
    max_companies: int = 2
    kind: str = 'discovery'
    web_research: bool = False

    @classmethod
    def parse(cls, data: dict) -> 'DiscoveryRequest':
        if not isinstance(data, dict) or set(data) - set(cls.__dataclass_fields__):
            raise ValueError('Discovery accepts description, mode, max_companies, web_research and kind only.')
        description = data.get('description')
        mode = data.get('mode', 'demo')
        if mode not in ('demo', 'live') or data.get('kind', 'discovery') != 'discovery':
            raise ValueError('Discovery mode must be demo or live, with kind=discovery.')
        if not isinstance(description, str) or not 1 <= len(description.strip()) <= 4000:
            raise ValueError('Enter a ticker, company name, or description of up to 4000 characters.')
        if mode == 'demo' and len(description.strip()) < 15:
            raise ValueError('Use Live for a real ticker or company name. The fictional demo needs a description of at least 15 characters.')
        limit = data.get('max_companies', 2)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 3:
            raise ValueError('max_companies must be an integer between 1 and 3.')
        web = data.get('web_research', False)
        if not isinstance(web, bool):
            raise ValueError('web_research must be true or false.')
        return cls(description.strip(), mode, limit, web_research=web)


def validate_schema(value: Any, schema: dict, path: str = '$') -> None:
    """Validate the deliberately small JSON Schema subset used by this project."""
    kind = schema.get('type')
    matches = {
        'object': isinstance(value, dict), 'array': isinstance(value, list),
        'string': isinstance(value, str), 'boolean': isinstance(value, bool),
        'number': isinstance(value, (int, float)) and not isinstance(value, bool),
    }
    if not matches.get(kind, False):
        raise ValueError(f'{path}: expected {kind}.')
    if kind == 'number' and not math.isfinite(value):
        raise ValueError(f'{path}: number must be finite.')
    if 'enum' in schema and value not in schema['enum']:
        raise ValueError(f'{path}: invalid enum value.')
    if kind == 'object':
        properties = schema['properties']
        if set(schema['required']) - set(value):
            raise ValueError(f'{path}: missing required fields.')
        if schema.get('additionalProperties') is False and set(value) - set(properties):
            raise ValueError(f'{path}: unexpected fields.')
        for key, item in value.items():
            if key in properties:
                validate_schema(item, properties[key], f'{path}.{key}')
    elif kind == 'array':
        if len(value) > 30:
            raise ValueError(f'{path}: at most 30 entries allowed.')
        for i, item in enumerate(value):
            validate_schema(item, schema['items'], f'{path}[{i}]')
    elif kind == 'string' and len(value) > 12000:
        raise ValueError(f'{path}: text exceeds 12000 characters.')
