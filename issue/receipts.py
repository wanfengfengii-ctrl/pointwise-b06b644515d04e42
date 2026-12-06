from dataclasses import dataclass

from room import Problem, canonical, identifier


@dataclass(frozen=True)
class IssueReceipt:
    receipt_id: str
    packet_id: str
    digest: str


def initialize_issued_packets(db):
    db.execute('''CREATE TABLE IF NOT EXISTS issued_packets (
        packet_id TEXT PRIMARY KEY, receipt_id TEXT NOT NULL UNIQUE, digest TEXT NOT NULL,
        packet BLOB NOT NULL, private_assignment TEXT NOT NULL
    )''')


def store_issued_packet(db, packet, receipt, private_assignment):
    saved = db.execute('''INSERT INTO issued_packets VALUES (?, ?, ?, ?, ?)
                          ON CONFLICT(packet_id) DO NOTHING''',
                       (receipt.packet_id, receipt.receipt_id, receipt.digest, packet,
                        canonical(private_assignment)))
    if saved.rowcount != 1:
        raise Problem(409, 'packet_already_issued', 'Use the original packet number to reissue the frozen packet')


def read_issue_receipt(db, packet_id):
    packet_id = identifier(packet_id, 'packet_id')
    row = db.execute('SELECT receipt_id, packet_id, digest FROM issued_packets WHERE packet_id = ?',
                     (packet_id,)).fetchone()
    if row is None:
        raise Problem(404, 'issue_not_found', f'No issued packet {packet_id}')
    return IssueReceipt(*row)


def read_issued_packet(db, packet_id):
    packet_id = identifier(packet_id, 'packet_id')
    row = db.execute('SELECT packet FROM issued_packets WHERE packet_id = ?', (packet_id,)).fetchone()
    if row is None:
        raise Problem(404, 'issue_not_found', f'No issued packet {packet_id}')
    return row[0]
