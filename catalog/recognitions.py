from dataclasses import dataclass

from catalog.originals import read_original
from catalog.samples import read_sample
from room import Problem, fields, identifier, text


@dataclass(frozen=True)
class Recognition:
    round_id: str
    reviewer: str
    source: str


def initialize_recognitions(db):
    db.execute('''CREATE TABLE IF NOT EXISTS recognitions (
        round_id TEXT NOT NULL, reviewer TEXT NOT NULL,
        source TEXT NOT NULL REFERENCES originals(original_id),
        PRIMARY KEY (round_id, reviewer, source)
    )''')


def record_recognition(db, value):
    data = fields(value, ('round_id', 'reviewer'), ('source', 'sample_id'))
    if ('source' in data) == ('sample_id' in data):
        raise Problem(400, 'invalid_recognition', 'Specify exactly one of source and sample_id')
    round_id = identifier(data['round_id'], 'round_id')
    reviewer = text(data['reviewer'], 'reviewer')
    if 'sample_id' in data:
        source = read_sample(db, data['sample_id']).original_id
    else:
        source = read_original(db, data['source']).original_id
    db.execute('INSERT INTO recognitions VALUES (?, ?, ?) ON CONFLICT DO NOTHING',
               (round_id, reviewer, source))
    return Recognition(round_id, reviewer, source)


def recognition_snapshot(db, round_id):
    round_id = identifier(round_id, 'round_id')
    rows = db.execute('''SELECT reviewer, source FROM recognitions
                         WHERE round_id = ? ORDER BY reviewer, source''', (round_id,))
    return {'round_id': round_id, 'recognitions': [{'reviewer': reviewer, 'source': source}
                                                   for reviewer, source in rows]}
