from dataclasses import dataclass

from catalog.originals import read_original
from room import Problem, fields, identifier


@dataclass(frozen=True)
class Sample:
    sample_id: str
    original_id: str


def initialize_samples(db):
    db.execute('''CREATE TABLE IF NOT EXISTS samples (
        sample_id TEXT PRIMARY KEY,
        original_id TEXT NOT NULL REFERENCES originals(original_id)
    )''')


def register_sample(db, value):
    data = fields(value, ('sample_id', 'original_id'))
    sample_id = identifier(data['sample_id'], 'sample_id')
    original = read_original(db, data['original_id'])
    saved = db.execute('INSERT INTO samples VALUES (?, ?) ON CONFLICT(sample_id) DO NOTHING',
                       (sample_id, original.original_id))
    if saved.rowcount != 1:
        raise Problem(409, 'sample_conflict', 'The sample identifier is already registered')
    return Sample(sample_id, original.original_id)


def read_sample(db, sample_id):
    sample_id = identifier(sample_id, 'sample_id')
    row = db.execute('SELECT sample_id, original_id FROM samples WHERE sample_id = ?', (sample_id,)).fetchone()
    if row is None:
        raise Problem(404, 'unknown_sample', f'Unknown sample {sample_id}')
    return Sample(*row)
