from dataclasses import dataclass

from intake.received import read_received_packet
from review.receipts import ReviewReceipt, list_accepted_receipts
from room import Problem


@dataclass(frozen=True)
class ClosingEntry:
    receipt: ReviewReceipt
    packet_digest: str

    def public(self):
        return {**self.receipt.public(), 'packet_digest': self.packet_digest}


def collect_formal_reviews(db, context):
    entries = []
    for receipt in list_accepted_receipts(db, context.round_id):
        packet = read_received_packet(db, receipt.received_id)
        envelope = packet.envelope
        if (envelope.packet_id != receipt.packet_id or envelope.round_id != context.round_id
                or not set(envelope.aliases).issuperset(receipt.aliases)):
            raise Problem(409, 'review_origin_conflict', 'A formal review does not match its received origin')
        entries.append(ClosingEntry(receipt, envelope.digest))
    return tuple(entries)
