from dataclasses import dataclass
from itertools import product

from issue.drafts import PacketDraft
from room import CountRule, Problem


@dataclass(frozen=True)
class PublicEvidence:
    sources: tuple[str, ...]
    worlds: tuple[tuple[str, ...], ...]

    def public(self):
        return {'sources': list(self.sources), 'worlds': [list(world) for world in self.worlds]}


def validate_public_evidence(evidence: PublicEvidence, draft: PacketDraft):
    if not evidence.worlds:
        raise Problem(409, 'contradictory_disclosures', 'The public disclosures have no common explanation')
    if draft.actual_sources not in evidence.worlds:
        raise Problem(409, 'draft_outside_evidence', 'The private draft is outside the public evidence')
    return evidence


def build_public_evidence(draft: PacketDraft):
    alias_by_sample = dict(zip(draft.sample_ids, draft.aliases, strict=True))
    constraints = []
    for disclosure in draft.disclosures:
        rule = disclosure.rule
        if rule.source not in draft.sources:
            raise Problem(400, 'source_outside_packet', 'A disclosure source is outside the declared packet sources')
        constraints.append(CountRule(tuple(alias_by_sample[sample] for sample in rule.members),
                                     rule.source, rule.minimum, rule.maximum))

    worlds = []
    for world in product(draft.sources, repeat=len(draft.aliases)):
        assignment = dict(zip(draft.aliases, world, strict=True))
        if all(rule.matches(assignment) for rule in constraints):
            worlds.append(world)
    return validate_public_evidence(PublicEvidence(draft.sources, tuple(worlds)), draft)
