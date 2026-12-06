from tests.support import RoomCase, old_fixed_packet, review_request


class ReviewTests(RoomCase):
    def test_offline_pair(self):
        pair = self.issue_and_receive('constrained')
        other = self.issue_and_receive('independent', disclosures=())
        self.issuer.stop()
        pair_view = self.site.ok('GET', '/received/received-constrained')
        other_view = self.site.ok('GET', '/received/received-independent')
        self.assertEqual(pair_view['explanations'], [['P', 'Q'], ['Q', 'P']])
        self.assertEqual(other_view['explanations'], [['P', 'P'], ['P', 'Q'], ['Q', 'P'], ['Q', 'Q']])
        self.submit(review_request('pair', pair, ['X', 'Y']), 'rejected')
        self.submit(review_request('control-pair', other, ['X', 'Y']), 'pending')
        self.assert_error(self.site, 'GET', '/reviews/pair', 404, 'review_not_found')
        self.assertEqual(self.site.ok('POST', '/close', {'round_id': 'evening'})['entries'], [])

    def test_one_sample_pending(self):
        packet = self.issue_and_receive('pair')
        self.issuer.stop()
        x = review_request('rx', packet, ['X'])
        y = review_request('ry', packet, ['Y'])
        for request in (x, y):
            pending = self.submit(request, 'pending')
            self.assertEqual(self.site.ok('GET', f"/reviews/{request['request_id']}"), pending)
        self.assert_error(self.site, 'POST', '/reviews', 409, 'request_conflict', {**y, 'mode': 'ordinary'})
        self.assertEqual(self.site.ok('GET', '/reviews/ry')['status'], 'pending')
        self.supplement('pair', 'X', 'P')
        self.submit(x, 'rejected')
        self.assert_error(self.site, 'GET', '/reviews/rx', 404, 'review_not_found')
        accepted = self.submit(y, 'accepted')
        self.assertEqual(accepted['receipt']['comment'], y['comment'])
        self.assertEqual(accepted['receipt']['origin'], {'received_id': 'received-pair', 'packet_id': 'pair', 'aliases': ['Y']})
        self.assertEqual(accepted['receipt']['accepted_sequence'], 1)
        self.assertEqual(self.submit(y, 'accepted'), accepted)

    def test_known_single_and_legacy_packet(self):
        p = self.issue_and_receive('known', selections=(('S', 'p-one'),), disclosures=('known-p',))
        legacy = self.receive(old_fixed_packet())
        self.issuer.stop()
        self.submit(review_request('known-p', p, ['S']), 'rejected')
        self.assertEqual(self.site.ok('GET', '/received/received-legacy-known')['explanations'], [['Q']])
        review = review_request('old-piece', legacy, ['L'])
        accepted = self.submit(review, 'accepted')
        self.site.restart()
        self.assertEqual(self.site.ok('GET', '/reviews/old-piece'), accepted)
        self.assertEqual(self.submit(review, 'accepted'), accepted)

    def test_invalid_selection_and_missing_snapshot(self):
        issued = self.issue('checked')
        from demo import LocalService
        from intake.http import serve_intake
        site = self.enterContext(LocalService(serve_intake, self.root / 'no-snapshot.sqlite'))
        packet = self.receive(issued, site)
        self.issuer.stop()
        self.assert_error(site, 'POST', '/reviews', 400, 'unknown_alias', review_request('invalid', packet, ['Z']))
        self.assert_error(site, 'POST', '/reviews', 400, 'invalid_array', review_request('empty', packet, []))
        self.assert_error(site, 'POST', '/reviews', 400, 'duplicate_id', review_request('duplicate', packet, ['X', 'X']))
        request = review_request('missing-snapshot', packet, ['X'])
        self.assert_error(site, 'POST', '/reviews', 409, 'snapshot_required', request)
        self.assert_error(site, 'GET', '/reviews/missing-snapshot', 404, 'review_not_found')
        self.submit(review_request('ordinary-offline', packet, ['X'], mode='ordinary'), 'accepted', site)
        site.ok('POST', '/recognition-snapshots', self.snapshot)
        self.submit(request, 'pending', site)
        unrecognized = {**request, 'request_id': 'other-reviewer', 'reviewer': '陈', 'aliases': ['X', 'Y']}
        self.submit(unrecognized, 'accepted', site)

    def test_ordinary_review(self):
        packet = self.issue_and_receive('ordinary')
        self.issuer.stop()
        request = review_request('plain', packet, ['X'], mode='ordinary', comment='  保留原评语和空格。  ')
        first = self.submit(request, 'accepted')
        self.assertEqual(first['receipt']['comment'], request['comment'])
        self.assertEqual(first['receipt']['accepted_sequence'], 1)
        self.assertEqual(self.submit(request, 'accepted'), first)
        self.assert_error(self.site, 'POST', '/reviews', 409, 'request_conflict', {**request, 'comment': '替换'})
        self.supplement('ordinary', 'X', 'P')
        self.site.restart()
        self.assertEqual(self.site.ok('GET', '/reviews/plain'), first)
        self.assertEqual(self.submit(request, 'accepted'), first)
        book = self.site.ok('POST', '/close', {'round_id': 'evening'})
        self.assertEqual([entry['receipt_id'] for entry in book['entries']], [first['receipt']['receipt_id']])
