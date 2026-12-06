from dataclasses import asdict, dataclass

from intake.view import read_intake_view
from review.blind import submit_blind_review
from review.ordinary import submit_ordinary_review
from review.receipts import read_first_receipt, read_request_state, review_outcome
from room import Problem, canonical, fields, identifier, identifiers, text


@dataclass(frozen=True)
class ReviewRequest:
    request_id: str
    received_id: str
    reviewer: str
    aliases: tuple[str, ...]
    mode: str
    comment: str

    @classmethod
    def parse(cls, value):
        data = fields(value, ('request_id', 'received_id', 'reviewer', 'aliases', 'mode', 'comment'))
        mode = data['mode']
        if mode not in ('blind', 'ordinary'):
            raise Problem(400, 'invalid_mode', 'Review mode must be blind or ordinary')
        return cls(identifier(data['request_id'], 'request_id'), identifier(data['received_id'], 'received_id'),
                   text(data['reviewer'], 'reviewer'), identifiers(data['aliases'], 'aliases'),
                   mode, text(data['comment'], 'comment'))

    def binding(self):
        return canonical(asdict(self))


def submit_review(db, value):
    request = ReviewRequest.parse(value)
    stored = read_request_state(db, request.request_id)
    if stored is not None:
        binding, state = stored
        if binding != request.binding():
            raise Problem(409, 'request_conflict', 'The review number already has different parameters')
        if state == 'accepted':
            return review_outcome(request.request_id, state, read_first_receipt(db, request.request_id))
        if state == 'rejected':
            return review_outcome(request.request_id, state)
    view = read_intake_view(db, request.received_id)
    if request.mode == 'ordinary':
        return submit_ordinary_review(db, request, view)
    return submit_blind_review(db, request, view)


def read_review(db, request_id):
    request_id = identifier(request_id, 'request_id')
    stored = read_request_state(db, request_id)
    if stored is None or stored[1] == 'rejected':
        raise Problem(404, 'review_not_found', f'No readable review for {request_id}')
    if stored[1] == 'pending':
        return review_outcome(request_id, 'pending')
    return review_outcome(request_id, 'accepted', read_first_receipt(db, request_id))
