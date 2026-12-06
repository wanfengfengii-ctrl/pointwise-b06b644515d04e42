import json
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from intake.http import serve_intake
from issue.http import serve_issue


class LocalService:
    def __init__(self, serve, database):
        self.serve = serve
        self.database = database
        self.server = None
        self.worker = None

    def start(self):
        if self.server is not None:
            raise RuntimeError('The service is already running')
        self.server = self.serve(self.database)
        self.worker = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        self.worker.start()
        return self

    def stop(self):
        if self.server is None:
            return
        self.server.shutdown()
        self.worker.join(timeout=5)
        self.server.server_close()
        if self.worker.is_alive():
            raise RuntimeError('The service thread did not stop')
        self.server = self.worker = None

    def restart(self):
        self.stop()
        return self.start()

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc, traceback):
        self.stop()

    def request(self, method, path, payload=None):
        if self.server is None:
            raise RuntimeError('The service is stopped')
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode('utf-8')
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)) as client:
            client.request(method, path, body, {'Content-Type': 'application/json'})
            response = client.getresponse()
            return response.status, json.loads(response.read())

    def ok(self, method, path, payload=None):
        status, result = self.request(method, path, payload)
        if status != 200:
            raise AssertionError((method, path, status, result))
        return result


def rule(members, source, minimum=1, maximum=1):
    return {'members': list(members), 'source': source, 'minimum': minimum, 'maximum': maximum}


def prepare_catalog(issuer):
    for source, label in [('P', '槐树下的印样'), ('Q', '独立登记的印样')]:
        issuer.ok('POST', '/originals', {'original_id': source, 'label': label, 'content': 'same-print-content'})
    for sample, source in [('p-one', 'P'), ('p-two', 'P'), ('q-one', 'Q')]:
        issuer.ok('POST', '/samples', {'sample_id': sample, 'original_id': source})
    disclosures = [
        ('pair', True, rule(['p-one', 'q-one'], 'P')),
        ('known-p', True, rule(['p-one'], 'P')),
        ('not-p', True, rule(['p-one'], 'Q')),
        ('known-q', True, rule(['q-one'], 'Q')),
        ('private', False, rule(['p-one'], 'P')),
    ]
    for name, authorized, statement in disclosures:
        issuer.ok('POST', '/disclosures', {'disclosure_id': name, 'authorized': authorized, 'rule': statement})
    for sample in ('p-one', 'p-two'):
        issuer.ok('POST', '/recognitions', {'round_id': 'matinee', 'reviewer': '林', 'sample_id': sample})


def packet_request(packet_id, *, selections=(('X', 'p-one'), ('Y', 'q-one')), disclosures=('pair',),
                   sources=('P', 'Q'), round_id='evening'):
    return {'packet_id': packet_id, 'round_id': round_id, 'previous_round_id': 'matinee',
            'samples': [{'alias': alias, 'sample_id': sample} for alias, sample in selections],
            'sources': list(sources), 'disclosures': list(disclosures)}


def review_request(request_id, received, aliases, *, mode='blind', comment='比较画面边缘的取舍。'):
    return {'request_id': request_id, 'received_id': received['received_id'], 'reviewer': '林',
            'aliases': list(aliases), 'mode': mode, 'comment': comment}


def run_demo(root):
    with LocalService(serve_issue, root / 'issue.sqlite') as issuer, LocalService(serve_intake, root / 'site.sqlite') as site:
        prepare_catalog(issuer)
        snapshot = issuer.ok('GET', '/recognitions/matinee')
        assert snapshot == {'round_id': 'matinee', 'recognitions': [{'reviewer': '林', 'source': 'P'}]}
        assert site.ok('POST', '/recognition-snapshots', snapshot) == snapshot
        single = issuer.ok('POST', '/packets', packet_request('single', selections=(('Y', 'q-one'),), disclosures=('known-q',)))
        pair = issuer.ok('POST', '/packets', packet_request('pair'))
        control = issuer.ok('POST', '/packets', packet_request('control', disclosures=()))
        assert issuer.ok('GET', '/packets/pair') == pair
        single_copy, pair_copy, control_copy = [site.ok('POST', '/receive', {'packet': item['packet']})
                                                for item in (single, pair, control)]
        issuer.stop()

        ordinary_request = review_request('ordinary', single_copy, ['Y'], mode='ordinary', comment='前景层次清楚。')
        ordinary = site.ok('POST', '/reviews', ordinary_request)
        x = review_request('x', pair_copy, ['X'])
        y = review_request('y', pair_copy, ['Y'], comment='亮部留白恰当。')
        both = review_request('both', pair_copy, ['X', 'Y'])
        independent = review_request('independent', control_copy, ['X', 'Y'])
        replies = [site.ok('POST', '/reviews', request) for request in (x, y, both, independent)]
        actual = [[reply['status'], reply['receipt'] is not None] for reply in replies]
        expected = [['pending', False], ['pending', False], ['rejected', False], ['pending', False]]
        assert actual == expected, actual

        request = {'packet_id': 'pair', 'rule': rule(['X'], 'P')}
        assert site.ok('POST', '/supplements', request)['supplements'] == [request['rule']]
        before_conflict = site.ok('GET', '/received/received-pair')
        conflict = {'packet_id': 'pair', 'rule': rule(['X'], 'Q')}
        status, reply = site.request('POST', '/supplements', conflict)
        assert status == 409 and reply['error'] == 'contradictory_supplement'
        assert site.ok('GET', '/received/received-pair') == before_conflict
        after_x = site.ok('POST', '/reviews', x)
        after_y = site.ok('POST', '/reviews', y)
        assert site.ok('POST', '/reviews', ordinary_request) == ordinary
        assert site.ok('POST', '/reviews', independent) == replies[3]
        book = site.ok('POST', '/close', {'round_id': 'evening'})
        site.restart()
        stored_book = site.ok('GET', '/books/book-evening')
        assert stored_book == book
        assert site.ok('GET', '/reviews/y') == after_y
        assert site.ok('GET', '/reviews/ordinary') == ordinary

        downstream = {'retries': [[entry['status'], entry['receipt'] is not None] for entry in (after_x, after_y)],
                      'book': [[entry['request_id'], entry['accepted_sequence'], entry['origin']['packet_id'],
                                entry['origin']['received_id'], entry['origin']['aliases'], entry['comment']]
                               for entry in stored_book['entries']]}
        downstream_expected = {'retries': [['rejected', False], ['accepted', True]],
                               'book': [['ordinary', 1, 'single', 'received-single', ['Y'], '前景层次清楚。'],
                                        ['y', 2, 'pair', 'received-pair', ['Y'], '亮部留白恰当。']]}
        assert downstream == downstream_expected, downstream
        record = {'case_id': 'v4', 'input': {'recognized': ['P'], 'pair_worlds': [['P', 'Q'], ['Q', 'P']],
                                            'control': 'X and Y independently have sources P or Q',
                                            'selections': [['X'], ['Y'], ['X', 'Y'], ['X', 'Y']],
                                            'supplement': request},
                  'expected': expected, 'actual': actual, 'downstream_expected': downstream_expected,
                  'downstream_actual': downstream,
                  'code_paths': ['issue/evidence.py', 'intake/supplements.py', 'review/eligibility.py',
                                 'review/requests.py', 'closing/collect.py', 'closing/seal.py'],
                  'oracle': 'In PQ and QP each single clears once and the pair clears zero times. In the control QQ clears. X=P leaves PQ. Only the ordinary review and Y have formal receipts, in that order.'}
        print('POINTWISE_SCENARIO ' + json.dumps(record, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    with TemporaryDirectory(prefix='photo-review-demo-') as directory:
        run_demo(Path(directory))
