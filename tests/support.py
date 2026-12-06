import hashlib
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import LocalService, packet_request, prepare_catalog, review_request, rule
from intake.http import serve_intake
from issue.http import serve_issue


class RoomCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix='photo-review-test-')))
        self.issuer = self.enterContext(LocalService(serve_issue, self.root / 'issue.sqlite'))
        self.site = self.enterContext(LocalService(serve_intake, self.root / 'site.sqlite'))
        prepare_catalog(self.issuer)
        self.snapshot = self.issuer.ok('GET', '/recognitions/matinee')
        self.site.ok('POST', '/recognition-snapshots', self.snapshot)

    def another_issuer(self):
        peer = self.enterContext(LocalService(serve_issue, self.root / 'peer-issue.sqlite'))
        prepare_catalog(peer)
        return peer

    def another_site(self):
        site = self.enterContext(LocalService(serve_intake, self.root / 'peer-site.sqlite'))
        site.ok('POST', '/recognition-snapshots', self.snapshot)
        return site

    def assert_error(self, service, method, route, status, error, payload=None):
        actual, result = service.request(method, route, payload)
        self.assertEqual(actual, status, result)
        self.assertEqual(result['error'], error)
        self.assertNotIn('receipt', result)

    def issue(self, packet_id, *, issuer=None, **kwargs):
        issuer = self.issuer if issuer is None else issuer
        return issuer.ok('POST', '/packets', packet_request(packet_id, **kwargs))

    def receive(self, issued, site=None):
        site = self.site if site is None else site
        return site.ok('POST', '/receive', {'packet': issued['packet']})

    def issue_and_receive(self, packet_id, **kwargs):
        return self.receive(self.issue(packet_id, **kwargs))

    def submit(self, request, expected, site=None):
        site = self.site if site is None else site
        response = site.ok('POST', '/reviews', request)
        self.assertEqual(response['request_id'], request['request_id'])
        self.assertEqual(response['status'], expected)
        if expected == 'accepted':
            self.assertIsInstance(response['receipt'], dict)
        else:
            self.assertIsNone(response['receipt'])
        return response

    def supplement(self, packet_id, alias, source):
        return self.site.ok('POST', '/supplements', {'packet_id': packet_id, 'rule': rule([alias], source)})

    @staticmethod
    def edit_store(service, sql, parameters):
        with closing(sqlite3.connect(service.database)) as db, db:
            db.execute(sql, parameters)


def old_fixed_packet():
    body = {'packet_id': 'legacy-known', 'round_id': 'evening', 'previous_round_id': 'matinee',
            'aliases': ['L'], 'evidence': {'sources': ['Q'], 'known': ['Q']}}
    serialized = json.dumps(body, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    digest = hashlib.sha256(serialized.encode('ascii')).hexdigest()
    packet = json.dumps({'version': 1, 'kind': 'photo-review', 'body': body, 'digest': digest},
                        sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return {'packet': packet}


__all__ = ['RoomCase', 'old_fixed_packet', 'packet_request', 'review_request', 'rule']
