from dataclasses import asdict, dataclass
from hashlib import sha256

from issue.drafts import prepare_draft
from issue.evidence import build_public_evidence
from issue.receipts import IssueReceipt, read_issue_receipt, read_issued_packet, store_issued_packet
from room import canonical


@dataclass(frozen=True)
class IssuedPacket:
    raw: bytes
    receipt: IssueReceipt

    def public(self):
        return {'packet': self.raw.decode('ascii'), 'receipt': asdict(self.receipt)}


def issue_packet(db, value):
    draft = prepare_draft(db, value)
    evidence = build_public_evidence(draft)
    body = {'packet_id': draft.packet_id, 'round_id': draft.round_id,
            'previous_round_id': draft.previous_round_id, 'aliases': list(draft.aliases),
            'evidence': evidence.public()}
    digest = sha256(canonical(body).encode('ascii')).hexdigest()
    raw = canonical({'version': 1, 'kind': 'photo-review', 'body': body, 'digest': digest}).encode('ascii')
    receipt = IssueReceipt(f'issued-{draft.packet_id}', draft.packet_id, digest)
    private_assignment = [
        {'alias': alias, 'sample_id': sample_id, 'source': source}
        for alias, sample_id, source in zip(draft.aliases, draft.sample_ids, draft.actual_sources, strict=True)
    ]
    store_issued_packet(db, raw, receipt, private_assignment)
    return IssuedPacket(raw, receipt)


def reissue_packet(db, packet_id):
    return IssuedPacket(read_issued_packet(db, packet_id), read_issue_receipt(db, packet_id))
