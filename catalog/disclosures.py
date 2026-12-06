import json
from dataclasses import dataclass

from catalog.originals import read_original
from catalog.samples import read_sample
from room import CountRule, Problem, canonical, count_rule, fields, identifier


@dataclass(frozen=True)
class Disclosure:
    disclosure_id: str
    authorized: bool
    rule: CountRule

    def public(self):
        return {'disclosure_id': self.disclosure_id, 'authorized': self.authorized,
                'rule': self.rule.public()}


def initialize_disclosures(db):
    db.execute('''CREATE TABLE IF NOT EXISTS disclosures (
        disclosure_id TEXT PRIMARY KEY, authorized INTEGER NOT NULL CHECK (authorized IN (0, 1)),
        rule TEXT NOT NULL
    )''')


def register_disclosure(db, value):
    data = fields(value, ('disclosure_id', 'authorized', 'rule'))
    disclosure_id = identifier(data['disclosure_id'], 'disclosure_id')
    authorized = data['authorized']
    if type(authorized) is not bool:
        raise Problem(400, 'invalid_authorization', 'authorized must be a boolean')
    rule = count_rule(data['rule'])
    read_original(db, rule.source)
    for sample_id in rule.members:
        read_sample(db, sample_id)
    saved = db.execute('INSERT INTO disclosures VALUES (?, ?, ?) ON CONFLICT(disclosure_id) DO NOTHING',
                       (disclosure_id, int(authorized), canonical(rule.public())))
    if saved.rowcount != 1:
        raise Problem(409, 'disclosure_conflict', 'The disclosure identifier is already registered')
    return Disclosure(disclosure_id, authorized, rule)


def read_authorized_disclosures(db, disclosure_ids, sample_ids):
    selected = set(sample_ids)
    disclosures = []
    for disclosure_id in disclosure_ids:
        row = db.execute('SELECT authorized, rule FROM disclosures WHERE disclosure_id = ?',
                         (disclosure_id,)).fetchone()
        if row is None:
            raise Problem(404, 'unknown_disclosure', f'Unknown disclosure {disclosure_id}')
        authorized, encoded_rule = row
        if not authorized:
            raise Problem(409, 'disclosure_not_authorized', f'Disclosure {disclosure_id} is private')
        rule = count_rule(json.loads(encoded_rule))
        if not selected.issuperset(rule.members):
            raise Problem(400, 'disclosure_outside_packet', f'Disclosure {disclosure_id} refers to an unselected sample')
        disclosures.append(Disclosure(disclosure_id, True, rule))
    return tuple(disclosures)
