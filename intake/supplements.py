import json
from dataclasses import dataclass

from intake.envelope import iter_public_explanations
from intake.received import find_received_packet
from room import CountRule, Problem, canonical, count_rule, fields


@dataclass(frozen=True)
class SupplementState:
    received_id: str
    rules: tuple[CountRule, ...]

    def public(self):
        return {'received_id': self.received_id, 'supplements': [rule.public() for rule in self.rules]}


def initialize_supplements(db):
    db.execute('''CREATE TABLE IF NOT EXISTS supplements (
        received_id TEXT PRIMARY KEY REFERENCES received_packets(received_id), rules TEXT NOT NULL
    )''')


def read_supplement_state(db, received_id):
    row = db.execute('SELECT rules FROM supplements WHERE received_id = ?', (received_id,)).fetchone()
    rules = () if row is None else tuple(count_rule(rule) for rule in json.loads(row[0]))
    return SupplementState(received_id, rules)


def iter_effective_explanations(envelope, state):
    for world in iter_public_explanations(envelope):
        assignment = dict(zip(envelope.aliases, world, strict=True))
        if all(rule.matches(assignment) for rule in state.rules):
            yield world


def apply_supplement(db, value):
    data = fields(value, ('packet_id', 'rule'))
    packet = find_received_packet(db, data['packet_id'])
    rule = count_rule(data['rule'])
    envelope = packet.envelope
    if rule.source not in envelope.sources or not set(envelope.aliases).issuperset(rule.members):
        raise Problem(400, 'supplement_outside_packet', 'Supplement members and source must belong to this packet')
    current = read_supplement_state(db, packet.received_id)
    if rule in current.rules:
        return current

    candidate = SupplementState(packet.received_id, current.rules + (rule,))
    if next(iter_effective_explanations(envelope, candidate), None) is None:
        raise Problem(409, 'contradictory_supplement', 'The supplement would remove every public explanation')
    db.execute('''INSERT INTO supplements VALUES (?, ?)
                  ON CONFLICT(received_id) DO UPDATE SET rules = excluded.rules''',
               (packet.received_id, canonical([item.public() for item in candidate.rules])))
    return candidate
