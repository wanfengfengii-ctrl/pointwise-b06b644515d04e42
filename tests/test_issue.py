import json

from issue.http import initialize_issue_store
from tests.support import RoomCase, packet_request, review_request, rule


class IssueTests(RoomCase):
    def test_receive_frozen_packet(self):
        issued = self.issue('single', selections=(('S', 'q-one'),), disclosures=('known-q',))
        self.assertEqual(issued['receipt']['packet_id'], 'single')
        self.assertEqual(self.issuer.ok('GET', '/packets/single'), issued)
        received = self.receive(issued)
        self.assertEqual(received['packet'], issued['packet'])
        self.assertEqual(received['digest'], issued['receipt']['digest'])
        self.assertEqual(received['aliases'], ['S'])
        self.assertEqual(received['received_id'], 'received-single')
        self.assertEqual(self.site.ok('GET', '/received/received-single')['explanations'], [['Q']])
        self.issuer.stop()
        self.submit(review_request('single-ordinary', received, ['S'], mode='ordinary'), 'accepted')

    def test_catalog_identity_and_recognition_snapshot(self):
        p = self.issuer.ok('GET', '/originals/P')
        q = self.issuer.ok('GET', '/originals/Q')
        self.assertEqual(p['content'], q['content'])
        self.assertEqual([p['original_id'], q['original_id']], ['P', 'Q'])
        self.assertEqual(self.issuer.ok('GET', '/samples/q-one'), {'sample_id': 'q-one', 'original_id': 'Q'})
        self.assert_error(self.issuer, 'POST', '/originals', 409, 'original_conflict', {**p, 'label': 'changed'})
        self.assert_error(self.issuer, 'POST', '/samples', 409, 'sample_conflict',
                          {'sample_id': 'q-one', 'original_id': 'P'})
        self.assert_error(self.issuer, 'POST', '/samples', 404, 'unknown_original',
                          {'sample_id': 'missing-item', 'original_id': 'unknown'})
        self.assert_error(self.issuer, 'POST', '/recognitions', 404, 'unknown_original',
                          {'round_id': 'matinee', 'reviewer': '林', 'source': 'unknown'})
        self.assertEqual(self.issuer.ok('GET', '/originals/P'), p)
        self.assertEqual(self.issuer.ok('GET', '/samples/q-one')['original_id'], 'Q')
        self.assertEqual(self.snapshot, {'round_id': 'matinee', 'recognitions': [{'reviewer': '林', 'source': 'P'}]})
        self.assertEqual(self.site.ok('POST', '/recognition-snapshots', self.snapshot), self.snapshot)
        self.assert_error(self.site, 'POST', '/recognition-snapshots', 409, 'snapshot_conflict',
                          {'round_id': 'matinee', 'recognitions': []})
        self.assertEqual(self.site.ok('POST', '/recognition-snapshots', self.snapshot), self.snapshot)

    def test_public_evidence_and_private_swap(self):
        first = self.issue('pair')
        second_issuer = self.another_issuer()
        second = self.issue('pair', issuer=second_issuer, selections=(('X', 'q-one'), ('Y', 'p-one')))
        self.assertEqual(first, second)
        envelope = json.loads(first['packet'])
        self.assertEqual(set(envelope['body']), {'packet_id', 'round_id', 'previous_round_id', 'aliases', 'evidence'})
        self.assertEqual(envelope['body']['evidence'], {'sources': ['P', 'Q'], 'worlds': [['P', 'Q'], ['Q', 'P']]})
        self.assertNotIn('p-one', first['packet'])
        self.assertNotIn('q-one', first['packet'])
        other_site = self.another_site()
        first_copy = self.receive(first)
        second_copy = self.receive(second, other_site)
        self.issuer.stop()
        second_issuer.stop()
        for aliases, expected in [(['X'], 'pending'), (['Y'], 'pending'), (['X', 'Y'], 'rejected')]:
            name = '-'.join(aliases)
            a = self.submit(review_request(name, first_copy, aliases), expected)
            b = self.submit(review_request(name, second_copy, aliases), expected, other_site)
            self.assertEqual(a, b)

    def test_incompatible_clues(self):
        self.issue('just-p', disclosures=('known-p',))
        self.issue('just-q', selections=(('X', 'q-one'), ('Y', 'p-one')), disclosures=('known-q',))
        request = packet_request('impossible', disclosures=('known-p', 'not-p'))
        self.assert_error(self.issuer, 'POST', '/packets', 409, 'contradictory_disclosures', request)
        self.assert_error(self.issuer, 'GET', '/packets/impossible', 404, 'issue_not_found')
        self.assertEqual(self.issue('impossible', disclosures=('known-p',))['receipt']['receipt_id'], 'issued-impossible')

    def test_unknown_or_unauthorized_issue_inputs(self):
        for packet_id, disclosures, status, error in [
            ('private-rule', ('private',), 409, 'disclosure_not_authorized'),
            ('outside-sample', ('pair',), 400, 'disclosure_outside_packet'),
            ('unknown-rule', ('absent',), 404, 'unknown_disclosure'),
        ]:
            with self.subTest(packet_id=packet_id):
                request = packet_request(packet_id, selections=(('X', 'p-one'),), disclosures=disclosures)
                self.assert_error(self.issuer, 'POST', '/packets', status, error, request)
                self.assert_error(self.issuer, 'GET', f'/packets/{packet_id}', 404, 'issue_not_found')
        unknown_sample = packet_request('missing', selections=(('X', 'missing'),), disclosures=())
        self.assert_error(self.issuer, 'POST', '/packets', 404, 'unknown_sample', unknown_sample)
        unknown_source = packet_request('unknown-source', sources=('P', 'Z'))
        self.assert_error(self.issuer, 'POST', '/packets', 404, 'unknown_original', unknown_source)
        self.assert_error(self.issuer, 'POST', '/disclosures', 404, 'unknown_original',
                          {'disclosure_id': 'unknown-source', 'authorized': True, 'rule': rule(['p-one'], 'Z')})

    def test_repeat_initialization(self):
        issued = self.issue('repeat-init')
        self.issuer.stop()
        self.edit_store(self.issuer, 'UPDATE originals SET label = ? WHERE original_id = ?', ('现场改名', 'reference'))
        initialize_issue_store(self.issuer.database)
        self.issuer.start()
        self.assertEqual(self.issuer.ok('GET', '/originals/reference')['label'], '现场改名')
        self.assertEqual(self.issuer.ok('GET', '/packets/repeat-init'), issued)
        self.assert_error(self.issuer, 'POST', '/packets', 409, 'packet_already_issued', packet_request('repeat-init'))
