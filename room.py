import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path


class Problem(Exception):
    def __init__(self, status, code, detail):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail


def fields(value, required, optional=()):
    if not isinstance(value, dict):
        raise Problem(400, 'invalid_fields', 'Expected a JSON object')
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    if missing or extra:
        raise Problem(400, 'invalid_fields', f'Missing {sorted(missing)}, unexpected {sorted(extra)}')
    return value


def text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise Problem(400, 'invalid_text', f'{field} must be nonempty text')
    try:
        value.encode('utf-8')
    except UnicodeError as error:
        raise Problem(400, 'invalid_text', f'{field} must be valid Unicode') from error
    return value


def identifier(value, field):
    value = text(value, field)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', value):
        raise Problem(400, 'invalid_id', f'{field} must be an ASCII identifier')
    return value


def array(value, field, *, nonempty=False):
    if not isinstance(value, list) or (nonempty and not value):
        raise Problem(400, 'invalid_array', f'{field} must be an array with the specified cardinality')
    return value


def identifiers(value, field, *, nonempty=True):
    result = tuple(identifier(item, field) for item in array(value, field, nonempty=nonempty))
    if len(result) != len(set(result)):
        raise Problem(400, 'duplicate_id', f'{field} contains duplicate identifiers')
    return result


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _reject_constant(value):
    raise ValueError(value)


def decode_json(value):
    try:
        return json.loads(value, parse_constant=_reject_constant)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise Problem(400, 'invalid_json', 'Expected valid JSON') from error


@dataclass(frozen=True)
class CountRule:
    members: tuple[str, ...]
    source: str
    minimum: int
    maximum: int

    def matches(self, assignment):
        count = sum(assignment[member] == self.source for member in self.members)
        return self.minimum <= count <= self.maximum

    def public(self):
        return {'members': list(self.members), 'source': self.source,
                'minimum': self.minimum, 'maximum': self.maximum}


def count_rule(value):
    data = fields(value, ('members', 'source', 'minimum', 'maximum'))
    members = tuple(sorted(identifiers(data['members'], 'members')))
    source = identifier(data['source'], 'source')
    minimum, maximum = data['minimum'], data['maximum']
    if type(minimum) is not int or type(maximum) is not int or not 0 <= minimum <= maximum <= len(members):
        raise Problem(400, 'invalid_count', 'Count bounds must be ordered integers within the member count')
    return CountRule(members, source, minimum, maximum)


def connect(database):
    db = sqlite3.connect(database, isolation_level=None)
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def transaction(db, *, write=False):
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield
        db.commit()
    except BaseException:
        if db.in_transaction:
            db.rollback()
        raise


def initial_records(section):
    path = Path(__file__).with_name('seed.json')
    return json.loads(path.read_text(encoding='utf-8'))[section]
