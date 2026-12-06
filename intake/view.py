from dataclasses import dataclass

from intake.received import ReceivedPacket, read_received_packet
from intake.supplements import SupplementState, iter_effective_explanations, read_supplement_state
from room import Problem


@dataclass(frozen=True)
class IntakeView:
    packet: ReceivedPacket
    supplements: SupplementState

    def explanations(self):
        return iter_effective_explanations(self.packet.envelope, self.supplements)

    def public(self):
        return {**self.packet.public(), 'supplements': self.supplements.public()['supplements'],
                'explanations': [list(world) for world in self.explanations()]}


def read_intake_view(db, received_id):
    packet = read_received_packet(db, received_id)
    return IntakeView(packet, read_supplement_state(db, packet.received_id))


def resolve_selection(view, aliases):
    if len(aliases) not in (1, 2) or len(set(aliases)) != len(aliases):
        raise Problem(400, 'invalid_selection', 'Select one alias or two distinct aliases')
    positions = {alias: position for position, alias in enumerate(view.packet.envelope.aliases)}
    if not positions.keys() >= set(aliases):
        raise Problem(400, 'unknown_alias', 'All selected aliases must occur in the received packet')
    return tuple(positions[alias] for alias in aliases)
