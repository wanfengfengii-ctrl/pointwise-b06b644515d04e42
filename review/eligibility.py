import json
from enum import StrEnum

from room import Problem, array, canonical, fields, identifier, text


class Eligibility(StrEnum):
    ACCEPTED = 'accepted'
    PENDING = 'pending'
    REJECTED = 'rejected'


def initialize_recognition_snapshots(db):
    db.execute('''CREATE TABLE IF NOT EXISTS recognition_snapshots (
        round_id TEXT PRIMARY KEY, facts TEXT NOT NULL
    )''')


def install_recognition_snapshot(db, value):
    data = fields(value, ('round_id', 'recognitions'))
    round_id = identifier(data['round_id'], 'round_id')
    observations = set()
    for fact in array(data['recognitions'], 'recognitions'):
        fact = fields(fact, ('reviewer', 'source'))
        observations.add((text(fact['reviewer'], 'reviewer'), identifier(fact['source'], 'source')))
    facts = sorted(observations)
    encoded = canonical(facts)
    row = db.execute('SELECT facts FROM recognition_snapshots WHERE round_id = ?', (round_id,)).fetchone()
    if row is None:
        db.execute('INSERT INTO recognition_snapshots VALUES (?, ?)', (round_id, encoded))
    elif row[0] != encoded:
        raise Problem(409, 'snapshot_conflict', 'This previous round already has a different recognition snapshot')
    return {'round_id': round_id, 'recognitions': [{'reviewer': reviewer, 'source': source}
                                                   for reviewer, source in facts]}


def read_recognized_sources(db, previous_round_id, reviewer):
    row = db.execute('SELECT facts FROM recognition_snapshots WHERE round_id = ?',
                     (previous_round_id,)).fetchone()
    if row is None:
        raise Problem(409, 'snapshot_required', 'Install the previous round recognition snapshot')
    return frozenset(source for name, source in json.loads(row[0]) if name == reviewer)


def evaluate_blind_eligibility(view, selection, recognized_sources):
    total = eligible = 0
    for world in view.explanations():
        total += 1
        if all(world[position] not in recognized_sources for position in selection):
            eligible += 1
    if total == 0:
        raise Problem(500, 'empty_effective_evidence', 'Received evidence lost all explanations')
    if eligible == total:
        return Eligibility.ACCEPTED
    if eligible == 0:
        return Eligibility.REJECTED
    return Eligibility.PENDING
