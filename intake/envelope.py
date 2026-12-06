from dataclasses import dataclass
from hashlib import sha256

from room import Problem, array, canonical, decode_json, fields, identifier, identifiers


@dataclass(frozen=True)
class ReceivedEnvelope:
    packet_id: str
    round_id: str
    previous_round_id: str
    aliases: tuple[str, ...]
    sources: tuple[str, ...]
    worlds: tuple[tuple[str, ...], ...]
    digest: str


def _decode_evidence(value, aliases):
    if isinstance(value, dict) and 'known' in value:
        data = fields(value, ('sources', 'known'))
        world_values = [data['known']]
    else:
        data = fields(value, ('sources', 'worlds'))
        world_values = array(data['worlds'], 'worlds', nonempty=True)
    sources = identifiers(data['sources'], 'sources')
    known_sources = set(sources)
    worlds = []
    for value in world_values:
        world = tuple(identifier(source, 'source') for source in array(value, 'world'))
        if len(world) != len(aliases) or not known_sources.issuperset(world):
            raise Problem(400, 'invalid_world', 'Each world must assign one declared source to each alias')
        worlds.append(world)
    if len(worlds) != len(set(worlds)):
        raise Problem(400, 'duplicate_world', 'Each public explanation must be unique')
    return sources, tuple(worlds)


def decode_envelope(raw):
    outer = fields(decode_json(raw), ('version', 'kind', 'body', 'digest'))
    if type(outer['version']) is not int or outer['version'] != 1 or outer['kind'] != 'photo-review':
        raise Problem(400, 'unsupported_packet', 'Unsupported packet kind or version')
    body = fields(outer['body'], ('packet_id', 'round_id', 'previous_round_id', 'aliases', 'evidence'))
    try:
        frozen = canonical(outer).encode('ascii')
        digest = sha256(canonical(body).encode('ascii')).hexdigest()
    except RecursionError as error:
        raise Problem(400, 'invalid_packet', 'Invalid nested packet data') from error
    if raw != frozen or outer['digest'] != digest:
        raise Problem(400, 'invalid_packet_integrity', 'Canonical packet bytes or digest do not match')
    packet_id = identifier(body['packet_id'], 'packet_id')
    round_id = identifier(body['round_id'], 'round_id')
    previous_round_id = identifier(body['previous_round_id'], 'previous_round_id')
    if round_id == previous_round_id:
        raise Problem(400, 'invalid_round', 'The previous round must differ from the review round')
    aliases = identifiers(body['aliases'], 'aliases')
    sources, worlds = _decode_evidence(body['evidence'], aliases)
    return ReceivedEnvelope(packet_id, round_id, previous_round_id, aliases, sources, worlds, digest)


def iter_public_explanations(envelope):
    yield from envelope.worlds
