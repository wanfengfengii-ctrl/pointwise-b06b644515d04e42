from intake.view import resolve_selection
from review.eligibility import Eligibility, evaluate_blind_eligibility, read_recognized_sources
from review.receipts import commit_first_receipt, review_outcome, save_pending_review, save_rejected_review


def submit_blind_review(db, request, view):
    selection = resolve_selection(view, request.aliases)
    recognized = read_recognized_sources(db, view.packet.envelope.previous_round_id, request.reviewer)
    eligibility = evaluate_blind_eligibility(view, selection, recognized)
    if eligibility is Eligibility.ACCEPTED:
        receipt = commit_first_receipt(db, request, view)
        return review_outcome(request.request_id, 'accepted', receipt)
    if eligibility is Eligibility.PENDING:
        return save_pending_review(db, request)
    return save_rejected_review(db, request)
