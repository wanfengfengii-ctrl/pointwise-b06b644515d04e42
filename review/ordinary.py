from intake.view import resolve_selection
from review.receipts import commit_first_receipt, review_outcome


def submit_ordinary_review(db, request, view):
    resolve_selection(view, request.aliases)
    receipt = commit_first_receipt(db, request, view)
    return review_outcome(request.request_id, 'accepted', receipt)
