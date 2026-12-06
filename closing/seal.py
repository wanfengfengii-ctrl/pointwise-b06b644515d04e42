from closing.collect import collect_formal_reviews
from closing.order import order_by_acceptance
from closing.read import ClosedBook, find_closed_book
from closing.rounds import read_round_context
from room import canonical


def initialize_closed_books(db):
    db.execute('''CREATE TABLE IF NOT EXISTS closed_books (
        book_id TEXT PRIMARY KEY, round_id TEXT NOT NULL UNIQUE REFERENCES rounds(round_id),
        title TEXT NOT NULL, entries TEXT NOT NULL
    )''')


def store_closed_book(db, book):
    db.execute('INSERT INTO closed_books VALUES (?, ?, ?, ?)',
               (book.book_id, book.round_id, book.title, canonical(book.entries)))


def close(db, round_id):
    context = read_round_context(db, round_id)
    book_id = f'book-{context.round_id}'
    stored = find_closed_book(db, book_id)
    if stored is not None:
        return stored
    entries = order_by_acceptance(collect_formal_reviews(db, context))
    book = ClosedBook(book_id, context.round_id, context.title, [entry.public() for entry in entries])
    store_closed_book(db, book)
    return book
