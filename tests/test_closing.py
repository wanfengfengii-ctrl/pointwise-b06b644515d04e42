from intake.http import initialize_intake_store
from tests.support import RoomCase, review_request


class ClosingTests(RoomCase):
    def test_read_after_restart(self):
        pair = self.issue_and_receive('pair')
        single = self.issue_and_receive('single', selections=(('Y', 'q-one'),), disclosures=('known-q',))
        other = self.issue_and_receive('other')
        self.issuer.stop()
        late = review_request('a-late', pair, ['Y'], comment='亮部留白。')
        early = review_request('z-early', single, ['Y'], mode='ordinary', comment='前景稳定。')
        waiting = review_request('waiting', other, ['Y'])
        self.submit(late, 'pending')
        first = self.submit(early, 'accepted')['receipt']
        self.submit(waiting, 'pending')
        self.supplement('pair', 'X', 'P')
        second = self.submit(late, 'accepted')['receipt']
        self.assertEqual([first['accepted_sequence'], second['accepted_sequence']], [1, 2])
        book = self.site.ok('POST', '/close', {'round_id': 'evening'})
        self.assertEqual(book['book_id'], 'book-evening')
        self.assertEqual(book['entries'], [{**first, 'packet_digest': single['digest']},
                                           {**second, 'packet_digest': pair['digest']}])
        expected_origins = [{'received_id': 'received-single', 'packet_id': 'single', 'aliases': ['Y']},
                            {'received_id': 'received-pair', 'packet_id': 'pair', 'aliases': ['Y']}]
        self.assertEqual([entry['origin'] for entry in book['entries']], expected_origins)
        self.assertEqual(self.site.ok('GET', '/reviews/waiting')['status'], 'pending')
        self.site.stop()
        self.edit_store(self.site, 'UPDATE rounds SET title = ? WHERE round_id = ?', ('同轮的现场标题', 'evening'))
        initialize_intake_store(self.site.database)
        self.site.start()
        self.assertEqual(self.site.ok('GET', '/rounds/evening')['title'], '同轮的现场标题')
        self.assertEqual(self.site.ok('GET', '/books/book-evening'), book)
        self.assertEqual(self.site.ok('POST', '/close', {'round_id': 'evening'}), book)
        self.assertEqual(self.site.ok('GET', '/reviews/a-late')['receipt'], second)
        self.assertEqual(self.site.ok('GET', '/reviews/z-early')['receipt'], first)

    def test_unknown_round_and_book(self):
        self.assert_error(self.site, 'POST', '/close', 404, 'unknown_round', {'round_id': 'new-round'})
        self.assert_error(self.site, 'GET', '/books/book-new-round', 404, 'book_not_found')
        known = self.site.ok('POST', '/rounds', {'round_id': 'new-round', 'title': '新轮次'})
        self.assertEqual(known, {'round_id': 'new-round', 'title': '新轮次'})
        self.assertEqual(self.site.ok('POST', '/close', {'round_id': 'new-round'}),
                         {'book_id': 'book-new-round', 'round_id': 'new-round', 'title': '新轮次', 'entries': []})
