import json
from dataclasses import dataclass

from room import Problem, canonical


@dataclass(frozen=True)
class ReviewReceipt:
    request_id: str
    accepted_sequence: int
    round_id: str
    reviewer: str
    mode: str
    comment: str
    received_id: str
    packet_id: str
    aliases: tuple[str, ...]

    def public(self):
        return {'request_id': self.request_id, 'receipt_id': f'review-{self.accepted_sequence}',
                'accepted_sequence': self.accepted_sequence, 'round_id': self.round_id,
                'reviewer': self.reviewer, 'mode': self.mode, 'comment': self.comment,
                'origin': {'received_id': self.received_id, 'packet_id': self.packet_id,
                           'aliases': list(self.aliases)}}


def initialize_review_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS review_requests (
        request_id TEXT PRIMARY KEY, binding TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('pending', 'rejected', 'accepted'))
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS formal_reviews (
        accepted_sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        request_id TEXT NOT NULL UNIQUE REFERENCES review_requests(request_id),
        round_id TEXT NOT NULL, detail TEXT NOT NULL
    )''')
    db.execute('CREATE INDEX IF NOT EXISTS reviews_by_round ON formal_reviews(round_id, accepted_sequence)')


def read_request_state(db, request_id):
    return db.execute('SELECT binding, state FROM review_requests WHERE request_id = ?', (request_id,)).fetchone()


def _save_state(db, request, state):
    saved = db.execute('''INSERT INTO review_requests VALUES (?, ?, ?)
            ON CONFLICT(request_id) DO UPDATE SET state = excluded.state
            WHERE review_requests.state = 'pending' AND review_requests.binding = excluded.binding''',
                       (request.request_id, request.binding(), state))
    if saved.rowcount != 1:
        raise Problem(409, 'request_conflict', 'A conflicting or terminal review already owns this number')


def review_outcome(request_id, state, receipt=None):
    return {'request_id': request_id, 'status': state,
            'receipt': None if receipt is None else receipt.public()}


def save_pending_review(db, request):
    _save_state(db, request, 'pending')
    return review_outcome(request.request_id, 'pending')


def save_rejected_review(db, request):
    _save_state(db, request, 'rejected')
    return review_outcome(request.request_id, 'rejected')


def commit_first_receipt(db, request, view):
    packet = view.packet
    envelope = packet.envelope
    detail = {'received_id': packet.received_id, 'packet_id': envelope.packet_id,
              'aliases': request.aliases, 'reviewer': request.reviewer,
              'mode': request.mode, 'comment': request.comment}
    _save_state(db, request, 'accepted')
    saved = db.execute('INSERT INTO formal_reviews(request_id, round_id, detail) VALUES (?, ?, ?)',
                       (request.request_id, envelope.round_id, canonical(detail)))
    return ReviewReceipt(request.request_id, saved.lastrowid, envelope.round_id, **detail)


def _receipt_from_row(row):
    request_id, sequence, round_id, raw_detail = row
    detail = json.loads(raw_detail)
    detail['aliases'] = tuple(detail['aliases'])
    return ReviewReceipt(request_id, sequence, round_id, **detail)


def read_first_receipt(db, request_id):
    row = db.execute('''SELECT request_id, accepted_sequence, round_id, detail FROM formal_reviews
                        WHERE request_id = ?''', (request_id,)).fetchone()
    if row is None:
        raise Problem(404, 'review_not_found', f'No formal review for {request_id}')
    return _receipt_from_row(row)


def list_accepted_receipts(db, round_id):
    rows = db.execute('''SELECT request_id, accepted_sequence, round_id, detail FROM formal_reviews
                         WHERE round_id = ?''', (round_id,))
    return tuple(_receipt_from_row(row) for row in rows)
