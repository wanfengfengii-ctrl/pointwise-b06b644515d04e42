import json

from tests.support import RoomCase, review_request, rule


class IntakeTests(RoomCase):
    def test_conflicting_copy(self):
        first = self.issue('shared-number')
        first_received = self.receive(first)
        peer = self.another_issuer()
        second = self.issue('shared-number', issuer=peer, disclosures=())
        first_body = json.loads(first['packet'])['body']
        second_body = json.loads(second['packet'])['body']
        self.assertEqual(first_body['aliases'], second_body['aliases'])
        self.assertNotEqual(first_body['evidence'], second_body['evidence'])
        self.assert_error(self.site, 'POST', '/receive', 409, 'different_packet_copy', {'packet': second['packet']})
        stored = self.site.ok('GET', '/received/received-shared-number')
        self.assertEqual(stored['packet'], first['packet'])
        self.assertEqual(stored['explanations'], [['P', 'Q'], ['Q', 'P']])
        self.site.restart()
        self.assertEqual(self.receive(first), first_received)
        self.assertEqual(self.site.ok('GET', '/received/received-shared-number'), stored)

    def test_rejects_changed_digest_and_noncanonical_bytes(self):
        issued = self.issue('checked')
        packet = json.loads(issued['packet'])
        packet['digest'] = '0' * 64
        changed = json.dumps(packet, sort_keys=True, separators=(',', ':'))
        for raw in (changed, ' ' + issued['packet']):
            self.assert_error(self.site, 'POST', '/receive', 400, 'invalid_packet_integrity', {'packet': raw})
        self.assert_error(self.site, 'GET', '/received/received-checked', 404, 'receipt_not_found')
        self.assertEqual(self.receive(issued)['received_id'], 'received-checked')

    def test_conflicting_supplement(self):
        target = self.issue_and_receive('target')
        other = self.issue_and_receive('other')
        self.issuer.stop()
        request = review_request('other-y', other, ['Y'])
        pending = self.submit(request, 'pending')
        untouched = self.site.ok('GET', '/received/received-other')
        state = self.supplement('target', 'X', 'P')
        self.assertEqual(state, {'received_id': target['received_id'], 'supplements': [rule(['X'], 'P')]})
        self.assertEqual(self.supplement('target', 'X', 'P'), state)
        narrowed = self.site.ok('GET', '/received/received-target')
        self.assertEqual(narrowed['packet'], target['packet'])
        self.assertEqual(narrowed['explanations'], [['P', 'Q']])
        self.assert_error(self.site, 'POST', '/supplements', 409, 'contradictory_supplement',
                          {'packet_id': 'target', 'rule': rule(['X'], 'Q')})
        self.assert_error(self.site, 'POST', '/supplements', 404, 'receipt_not_found',
                          {'packet_id': 'absent', 'rule': rule(['X'], 'P')})
        self.assert_error(self.site, 'POST', '/supplements', 400, 'supplement_outside_packet',
                          {'packet_id': 'target', 'rule': rule(['Z'], 'P')})
        self.assert_error(self.site, 'POST', '/supplements', 400, 'supplement_outside_packet',
                          {'packet_id': 'target', 'rule': rule(['X'], 'Z')})
        self.site.restart()
        self.assertEqual(self.site.ok('GET', '/received/received-target'), narrowed)
        self.assertEqual(self.site.ok('GET', '/received/received-other'), untouched)
        self.assertEqual(self.submit(request, 'pending'), pending)
        self.submit(review_request('target-y', target, ['Y']), 'accepted')
