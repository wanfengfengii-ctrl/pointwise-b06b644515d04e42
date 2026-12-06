from dataclasses import dataclass

from intake.envelope import ReceivedEnvelope, decode_envelope
from room import Problem, identifier


@dataclass(frozen=True)
class ReceivedPacket:
    received_id: str
    raw: bytes
    envelope: ReceivedEnvelope

    def public(self):
        envelope = self.envelope
        return {'received_id': self.received_id, 'packet_id': envelope.packet_id,
                'round_id': envelope.round_id, 'previous_round_id': envelope.previous_round_id,
                'aliases': list(envelope.aliases), 'digest': envelope.digest,
                'packet': self.raw.decode('ascii')}


def initialize_received_packets(db):
    db.execute('''CREATE TABLE IF NOT EXISTS received_packets (
        received_id TEXT PRIMARY KEY, packet_id TEXT NOT NULL UNIQUE, packet BLOB NOT NULL
    )''')


def receive_packet(db, raw):
    envelope = decode_envelope(raw)
    original = db.execute('SELECT received_id, packet FROM received_packets WHERE packet_id = ?',
                          (envelope.packet_id,)).fetchone()
    if original is not None:
        received_id, frozen_raw = original
        if raw != frozen_raw:
            raise Problem(409, 'different_packet_copy', 'Different bytes are already filed under this packet number')
        return ReceivedPacket(received_id, frozen_raw, envelope)
    received_id = f'received-{envelope.packet_id}'
    db.execute('INSERT INTO received_packets VALUES (?, ?, ?)', (received_id, envelope.packet_id, raw))
    return ReceivedPacket(received_id, raw, envelope)


def read_received_packet(db, received_id):
    received_id = identifier(received_id, 'received_id')
    row = db.execute('SELECT packet FROM received_packets WHERE received_id = ?', (received_id,)).fetchone()
    if row is None:
        raise Problem(404, 'receipt_not_found', f'Unknown received packet {received_id}')
    raw = row[0]
    return ReceivedPacket(received_id, raw, decode_envelope(raw))


def find_received_packet(db, packet_id):
    packet_id = identifier(packet_id, 'packet_id')
    row = db.execute('SELECT received_id, packet FROM received_packets WHERE packet_id = ?', (packet_id,)).fetchone()
    if row is None:
        raise Problem(404, 'receipt_not_found', f'Packet {packet_id} has not been received')
    received_id, raw = row
    return ReceivedPacket(received_id, raw, decode_envelope(raw))
