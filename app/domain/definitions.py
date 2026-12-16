"""Typed declarative definitions; no configuration is executed as code."""
from pathlib import Path
from graphlib import TopologicalSorter, CycleError
import hashlib
import json
import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

ROOT = Path(__file__).resolve().parents[2]
GUARDS = {'report_present', 'mandatory_answered', 'questioning_complete',
          'reporter_confirmed', 'analyst_authenticated'}


class Definition(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Transition(Definition):
    source: str
    event: str
    target: str
    guard: str


class Workflow(Definition):
    version: str
    start: str
    terminal: list[str]
    states: list[str]
    transitions: list[Transition]

    @model_validator(mode='after')
    def valid_graph(self):
        states = set(self.states)
        if len(states) != len(self.states) or not states:
            raise ValueError('States must be nonempty and unique')
        if self.start not in states or not self.terminal or not set(self.terminal) <= states:
            raise ValueError('Unknown start or terminal state')
        if len(set(self.terminal)) != len(self.terminal):
            raise ValueError('Duplicate terminal state')
        seen = set()
        for edge in self.transitions:
            if edge.source not in states or edge.target not in states:
                raise ValueError('Transition references unknown state')
            if edge.guard not in GUARDS:
                raise ValueError('Unknown guard')
            if edge.source in self.terminal:
                raise ValueError('Terminal state has outgoing transition')
            key = (edge.source, edge.event)
            if key in seen:
                raise ValueError('Ambiguous transition for state/event')
            seen.add(key)
        reachable = {self.start}
        while True:
            expanded = reachable | {e.target for e in self.transitions if e.source in reachable}
            if expanded == reachable:
                break
            reachable = expanded
        if reachable != states:
            raise ValueError('Unreachable workflow state')
        finishing = set(self.terminal)
        while True:
            expanded = finishing | {e.source for e in self.transitions if e.target in finishing}
            if expanded == finishing:
                break
            finishing = expanded
        if finishing != states:
            raise ValueError('State has no path to a terminal')
        return self


class Question(Definition):
    id: str
    text: str = Field(min_length=10)
    required: bool
    reason: str = Field(min_length=10)
    eligible_when: dict[str, StrictBool] = Field(default_factory=dict)


class QuestionBank(Definition):
    version: str
    questions: list[Question]


class Rule(Definition):
    id: str
    when: dict[str, StrictBool] = Field(min_length=1)
    severity_floor: int = Field(ge=1, le=4)
    reason: str = Field(min_length=10)


class RuleBook(Definition):
    version: str
    rules: list[Rule]


class Taxonomy(Definition):
    version: str
    categories: list[str]
    severities: dict[int, str]


class Network(Definition):
    version: str
    parents: dict[str, list[str]]


class Bundle(Definition):
    workflow: Workflow
    questions: QuestionBank
    rules: RuleBook
    taxonomy: Taxonomy
    network: Network

    @model_validator(mode='after')
    def references(self):
        questions = self.questions.questions
        ids = {q.id for q in questions}
        if not questions or len(ids) != len(questions):
            raise ValueError('Question IDs must be unique and nonempty')
        rules = self.rules.rules
        if not rules or len({r.id for r in rules}) != len(rules):
            raise ValueError('Rule IDs must be unique and nonempty')
        for q in questions:
            if not q.eligible_when.keys() <= ids or q.id in q.eligible_when:
                raise ValueError('Unknown or self-referencing question eligibility')
            if q.required and q.eligible_when:
                raise ValueError('Mandatory checks cannot be conditionally hidden')
        try:
            tuple(TopologicalSorter({q.id: q.eligible_when for q in questions}).static_order())
        except CycleError as exc:
            raise ValueError('Cyclic question eligibility') from exc
        required = {q.id for q in questions if q.required}
        for rule in rules:
            if not rule.when.keys() <= required:
                raise ValueError('Hard rules must use mandatory evidence')
        if len(set(self.taxonomy.categories)) != 6 or len(self.taxonomy.categories) != 6:
            raise ValueError('Expected six distinct categories')
        if set(self.taxonomy.severities) != {1, 2, 3, 4}:
            raise ValueError('Severity scale must be 1 through 4')
        parents = self.network.parents
        if set(parents) != ids | {'category', 'severity'}:
            raise ValueError('Network nodes must match taxonomy and questions')
        for node, refs in parents.items():
            if len(set(refs)) != len(refs) or not set(refs) <= parents.keys() or node in refs:
                raise ValueError('Invalid network parent')
        try:
            tuple(TopologicalSorter(parents).static_order())
        except CycleError as exc:
            raise ValueError('Network must be acyclic') from exc
        return self

    @property
    def fingerprint(self):
        encoded = json.dumps(self.model_dump(), sort_keys=True).encode()
        return hashlib.sha256(encoded).hexdigest()


class UniqueKeyLoader(yaml.SafeLoader):
    """Reject duplicate YAML keys rather than silently replacing safety settings."""


def unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise ValueError(f'Duplicate YAML key: {key}')
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def load_bundle(directory: Path = ROOT / 'config') -> Bundle:
    return Bundle.model_validate({name: yaml.load((directory / f'{name}.yaml').read_text(), Loader=UniqueKeyLoader)
                                  for name in Bundle.model_fields})
