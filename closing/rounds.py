from dataclasses import dataclass

from room import Problem, fields, identifier, initial_records, text


@dataclass(frozen=True)
class RoundContext:
    round_id: str
    title: str


def initialize_rounds(db):
    db.execute('CREATE TABLE IF NOT EXISTS rounds (round_id TEXT PRIMARY KEY, title TEXT NOT NULL)')
    db.executemany('INSERT INTO rounds VALUES (:round_id, :title) ON CONFLICT(round_id) DO NOTHING',
                   initial_records('rounds'))


def register_round(db, value):
    data = fields(value, ('round_id', 'title'))
    context = RoundContext(identifier(data['round_id'], 'round_id'), text(data['title'], 'title'))
    saved = db.execute('INSERT INTO rounds VALUES (?, ?) ON CONFLICT(round_id) DO NOTHING',
                       (context.round_id, context.title))
    if saved.rowcount != 1:
        raise Problem(409, 'round_conflict', 'This round is already registered')
    return context


def read_round_context(db, round_id):
    round_id = identifier(round_id, 'round_id')
    row = db.execute('SELECT round_id, title FROM rounds WHERE round_id = ?', (round_id,)).fetchone()
    if row is None:
        raise Problem(404, 'unknown_round', f'Unknown round {round_id}')
    return RoundContext(*row)
