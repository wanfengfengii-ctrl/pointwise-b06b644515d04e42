from dataclasses import dataclass

from catalog.disclosures import Disclosure, read_authorized_disclosures
from catalog.originals import read_original
from catalog.samples import read_sample
from room import Problem, array, fields, identifier, identifiers


@dataclass(frozen=True)
class PacketDraft:
    packet_id: str
    round_id: str
    previous_round_id: str
    aliases: tuple[str, ...]
    sample_ids: tuple[str, ...]
    actual_sources: tuple[str, ...]
    sources: tuple[str, ...]
    disclosures: tuple[Disclosure, ...]


def prepare_draft(db, value):
    data = fields(value, ('packet_id', 'round_id', 'previous_round_id', 'samples', 'sources'),
                  ('disclosures',))
    packet_id = identifier(data['packet_id'], 'packet_id')
    round_id = identifier(data['round_id'], 'round_id')
    previous_round_id = identifier(data['previous_round_id'], 'previous_round_id')
    if round_id == previous_round_id:
        raise Problem(400, 'invalid_round', 'The previous round must differ from the review round')

    aliases, sample_ids, actual_sources = [], [], []
    for item in array(data['samples'], 'samples', nonempty=True):
        item = fields(item, ('alias', 'sample_id'))
        alias = identifier(item['alias'], 'alias')
        sample = read_sample(db, item['sample_id'])
        aliases.append(alias)
        sample_ids.append(sample.sample_id)
        actual_sources.append(sample.original_id)
    if len(aliases) != len(set(aliases)) or len(sample_ids) != len(set(sample_ids)):
        raise Problem(400, 'duplicate_sample', 'Packet aliases and selected samples must each be unique')

    sources = tuple(sorted(identifiers(data['sources'], 'sources')))
    for source in sources:
        read_original(db, source)
    disclosure_ids = identifiers(data.get('disclosures', []), 'disclosures', nonempty=False)
    disclosures = read_authorized_disclosures(db, disclosure_ids, sample_ids)
    return PacketDraft(packet_id, round_id, previous_round_id, tuple(aliases), tuple(sample_ids),
                       tuple(actual_sources), sources, disclosures)
