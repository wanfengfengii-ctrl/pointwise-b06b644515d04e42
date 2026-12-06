import json
from dataclasses import asdict, dataclass

from room import Problem, identifier


@dataclass(frozen=True)
class ClosedBook:
    book_id: str
    round_id: str
    title: str
    entries: list[dict]

    def public(self):
        return asdict(self)


def find_closed_book(db, book_id):
    row = db.execute('SELECT book_id, round_id, title, entries FROM closed_books WHERE book_id = ?',
                     (book_id,)).fetchone()
    if row is None:
        return None
    stored_id, round_id, title, entries = row
    return ClosedBook(stored_id, round_id, title, json.loads(entries))


def read_closed(db, book_id):
    book_id = identifier(book_id, 'book_id')
    book = find_closed_book(db, book_id)
    if book is None:
        raise Problem(404, 'book_not_found', f'Unknown book {book_id}')
    return book
