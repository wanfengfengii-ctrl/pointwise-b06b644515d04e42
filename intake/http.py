from contextlib import closing
from dataclasses import asdict

from closing.read import read_closed
from closing.rounds import initialize_rounds, read_round_context, register_round
from closing.seal import close, initialize_closed_books
from intake.received import initialize_received_packets, receive_packet
from intake.supplements import apply_supplement, initialize_supplements
from intake.view import read_intake_view
from review.eligibility import initialize_recognition_snapshots, install_recognition_snapshot
from review.receipts import initialize_review_store
from review.requests import read_review, submit_review
from room import Problem, connect, fields, text, transaction
from transport import RoomHandler, RoomServer, run_service


def initialize_intake_store(database):
    with closing(connect(database)) as db, transaction(db, write=True):
        initialize_received_packets(db)
        initialize_supplements(db)
        initialize_recognition_snapshots(db)
        initialize_review_store(db)
        initialize_rounds(db)
        initialize_closed_books(db)


class IntakeHandler(RoomHandler):
    def route(self, db, method, path, payload):
        match method, path:
            case 'POST', ('receive',):
                data = fields(payload, ('packet',))
                raw = text(data['packet'], 'packet').encode('utf-8')
                return receive_packet(db, raw).public()
            case 'GET', ('received', received_id):
                return read_intake_view(db, received_id).public()
            case 'POST', ('supplements',):
                return apply_supplement(db, payload).public()
            case 'POST', ('recognition-snapshots',):
                return install_recognition_snapshot(db, payload)
            case 'POST', ('reviews',):
                return submit_review(db, payload)
            case 'GET', ('reviews', request_id):
                return read_review(db, request_id)
            case 'POST', ('rounds',):
                return asdict(register_round(db, payload))
            case 'GET', ('rounds', round_id):
                return asdict(read_round_context(db, round_id))
            case 'POST', ('close',):
                data = fields(payload, ('round_id',))
                return close(db, data['round_id']).public()
            case 'GET', ('books', book_id):
                return read_closed(db, book_id).public()
        raise Problem(404, 'unknown_route', 'Unknown workshop route')


def serve_intake(database, host='127.0.0.1', port=0):
    initialize_intake_store(database)
    return RoomServer(database, IntakeHandler, host, port)


if __name__ == '__main__':
    run_service(serve_intake, 'Photography workshop intake service')
