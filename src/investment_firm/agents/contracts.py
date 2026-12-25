"""Shared structured output schema; all source claims require known evidence IDs."""

from ..models import validate_schema
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from enum import Enum
from pydantic import create_model


class ClaimOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str
    evidence_ids: list[str] = Field(min_length=1, max_length=30)


class QuestionOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    question: str
    reason: str
    priority: Literal['critical', 'useful']
    acceptance_criteria: str


class AgentOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    summary: str
    claims: list[ClaimOutput] = Field(max_length=6)
    questions: list[QuestionOutput] = Field(max_length=6)
    unresolved: list[str] = Field(max_length=6)
    recommendation: Literal['no_decision', 'candidate', 'watchlist', 'reject', 'insufficient_evidence']
    thesis_breakers: list[str] = Field(max_length=6)


def cited_output_schema(known_ids: set[str] | None, allow_decision=True):
    """Constrain model-generated references to the exact evidence snapshot."""
    base = AgentOutput
    if known_ids:
        evidence_type = Enum('EvidenceId', {f'E{index}': value for index, value in enumerate(sorted(known_ids))}, type=str)

        class CitedClaimBase(ClaimOutput):
            model_config = ConfigDict(extra='forbid', use_enum_values=True)

        claim_type = create_model('CitedClaimOutput', __base__=CitedClaimBase,
            evidence_ids=(list[evidence_type], Field(min_length=1, max_length=30)))
        base = create_model('CitedAgentOutput', __base__=AgentOutput,
            claims=(list[claim_type], Field(max_length=6)))
    if not allow_decision:
        recommendation = Enum('NonDecisionRecommendation', {'NO_DECISION': 'no_decision'}, type=str)
        base = create_model('NonDecisionAgentOutput', __base__=base, recommendation=(recommendation, ...))
    return base


class DiscoveryCandidate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ticker: str
    company: str
    reason: str
    evidence_ids: list[str] = Field(min_length=1, max_length=6)
    unverified_criteria: list[str] = Field(max_length=8)


class DiscoverySelection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    summary: str
    criteria: list[str] = Field(min_length=1, max_length=8)
    candidates: list[DiscoveryCandidate] = Field(max_length=6)
    limitations: list[str] = Field(max_length=8)


def obj(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}


STRING = {'type': 'string'}
STRINGS = {'type': 'array', 'items': STRING}
QUESTION = obj({'question': STRING, 'reason': STRING,
                'priority': {'type': 'string', 'enum': ['critical', 'useful']}, 'acceptance_criteria': STRING})
REPORT_SCHEMA = obj({
    'summary': STRING,
    'claims': {'type': 'array', 'items': obj({'text': STRING, 'evidence_ids': STRINGS})},
    'questions': {'type': 'array', 'items': QUESTION},
    'unresolved': STRINGS,
    'recommendation': {'type': 'string', 'enum': ['no_decision', 'candidate', 'watchlist', 'reject', 'insufficient_evidence']},
    'thesis_breakers': STRINGS,
})


def validate_report(report: dict, known_ids: set[str]):
    validate_schema(report, REPORT_SCHEMA)
    if not report['summary'].strip():
        raise ValueError('Agent summary cannot be empty.')
    for claim in report['claims']:
        if not claim['text'].strip() or not claim['evidence_ids']:
            raise ValueError('Each claim requires text and at least one evidence ID.')
        if set(claim['evidence_ids']) - known_ids:
            raise ValueError('Agent cited unknown evidence IDs; report rejected.')
    for question in report['questions']:
        if any(not question[key].strip() for key in ('question', 'reason', 'acceptance_criteria')):
            raise ValueError('Research questions require a question, reason and acceptance criteria.')
