from dataclasses import dataclass

from room import Problem, fields, identifier, initial_records, text


@dataclass(frozen=True)
class Original:
    original_id: str
    label: str
    content: str


def initialize_originals(db):
    db.execute('''CREATE TABLE IF NOT EXISTS originals (
        original_id TEXT PRIMARY KEY, label TEXT NOT NULL, content TEXT NOT NULL
    )''')
    db.executemany(
        'INSERT INTO originals VALUES (:original_id, :label, :content) ON CONFLICT(original_id) DO NOTHING',
        initial_records('originals'),
    )


def register_original(db, value):
    data = fields(value, ('original_id', 'label', 'content'))
    original = Original(identifier(data['original_id'], 'original_id'),
                        text(data['label'], 'label'), text(data['content'], 'content'))
    saved = db.execute('INSERT INTO originals VALUES (?, ?, ?) ON CONFLICT(original_id) DO NOTHING',
                       (original.original_id, original.label, original.content))
    if saved.rowcount != 1:
        raise Problem(409, 'original_conflict', 'The original identifier is already registered')
    return original


def read_original(db, original_id):
    original_id = identifier(original_id, 'original_id')
    row = db.execute('SELECT original_id, label, content FROM originals WHERE original_id = ?',
                     (original_id,)).fetchone()
    if row is None:
        raise Problem(404, 'unknown_original', f'Unknown original {original_id}')
    return Original(*row)
