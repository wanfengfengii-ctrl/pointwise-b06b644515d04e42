import argparse
import json
import signal
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection, RemoteDisconnected
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from demo import LocalService, packet_request, review_request, rule
from intake.http import serve_intake
from issue.http import serve_issue


def request(endpoint, method, path, payload=None):
    url = urlsplit(endpoint)
    if (url.scheme, url.hostname, url.path) not in (
        ("http", "127.0.0.1", ""), ("http", "127.0.0.1", "/")
    ) or not url.port or url.username or url.query or url.fragment:
        raise ValueError("Expected a loopback endpoint such as http://127.0.0.1:8012")
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    with closing(HTTPConnection(url.hostname, url.port, timeout=8)) as client:
        client.request(method, path, body, {"Content-Type": "application/json"})
        response = client.getresponse()
        return response.status, json.loads(response.read())


def at(endpoint):
    def ok(method, path, payload=None):
        status, result = request(endpoint, method, path, payload)
        if status != 200:
            raise AssertionError((method, path, status, result))
        return result
    return ok


SAMPLES = (("X", "fixture-p", "P"), ("Y", "fixture-q", "Q"),
           ("Z", "fixture-r", "R"), ("W", "fixture-s", "S"))
DISCLOSURES = (
    ("fixture-xy-no-r", rule(["fixture-p", "fixture-q"], "R", 0, 0)),
    ("fixture-xy-no-s", rule(["fixture-p", "fixture-q"], "S", 0, 0)),
    ("fixture-z-is-r", rule(["fixture-r"], "R")),
    ("fixture-w-is-s", rule(["fixture-s"], "S")),
    ("fixture-xy-apart", rule(["fixture-p", "fixture-q"], "P")),
)


def seed(issuer):
    for _, sample, original in SAMPLES:
        issuer("POST", "/originals", {"original_id": original, "label": original,
                                      "content": "private-print-" + original})
        issuer("POST", "/samples", {"sample_id": sample, "original_id": original})

    for name, statement in DISCLOSURES:
        issuer("POST", "/disclosures", {"disclosure_id": name, "authorized": True, "rule": statement})


def prepare(issuer, source, target, packet_id, *, apart=False, trial=False):
    disclosures = DISCLOSURES if apart else DISCLOSURES[:-1]
    payload = packet_request(packet_id, selections=[(alias, sample) for alias, sample, _ in SAMPLES],
                             sources=["P", "Q", "R", "S"], disclosures=[name for name, _ in disclosures])
    if trial:
        payload["trial"] = {"reviewer": "林", "source_desk": "alpha", "target_desk": "beta",
                            "groups": [{"group_id": "move", "aliases": ["X", "Y", "W"]},
                                       {"group_id": "keep", "aliases": ["Z"]}]}
    issued = issuer("POST", "/packets", payload)
    if not trial:
        snapshot = issuer("GET", "/recognitions/matinee")
        for desk in (source, target):
            desk("POST", "/recognition-snapshots", snapshot)
    take_in = {"packet": issued["packet"]}
    return {"source": source("POST", "/receive", take_in),
            "target": target("POST", "/receive", take_in)}


def control(issuer, source, target):
    seed(issuer)
    packets = prepare(issuer, source, target, "handoff-control")
    independent = prepare(issuer, source, target, "handoff-apart", apart=True)
    assert packets["source"]["packet"] == packets["target"]["packet"]
    for private in ("fixture-p", "fixture-q", "fixture-r", "fixture-s", "private-print-"):
        assert private not in packets["source"]["packet"], private
    worlds = source("GET", "/received/" + packets["source"]["received_id"])["explanations"]
    other_worlds = source("GET", "/received/" + independent["source"]["received_id"])["explanations"]
    x = source("POST", "/reviews", review_request("control-x", packets["source"], ["X"]))
    y = target("POST", "/reviews", review_request("control-y", packets["target"], ["Y"]))
    actual = {"worlds": ["".join(world) for world in worlds],
              "apart_worlds": ["".join(world) for world in other_worlds],
              "reviews": [x["status"], y["status"]]}
    expected = {"worlds": ["PPRS", "PQRS", "QPRS", "QQRS"],
                "apart_worlds": ["PQRS", "QPRS"], "reviews": ["accepted", "accepted"]}
    assert actual == expected, actual
    assert x["receipt"] and y["receipt"]
    print("POINTWISE_SCENARIO " + json.dumps({"case_id": "ordinary-two-desks",
        "expected": expected, "actual": actual}, sort_keys=True))


def lose_reply(endpoint, path, payload):
    forwarded = []

    class Relay(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            forwarded.append(request(endpoint, "POST", self.path, body))
            self.close_connection = True

    with HTTPServer(("127.0.0.1", 0), Relay) as relay, ThreadPoolExecutor(max_workers=1) as workers:
        relay.timeout = 10
        handling = workers.submit(relay.handle_request)
        try:
            request(f"http://127.0.0.1:{relay.server_port}", "POST", path, payload)
        except RemoteDisconnected:
            pass
        else:
            raise AssertionError("The client received a reply")
        handling.result(timeout=10)
    wanted = "accepted" if path == "/reviews" else "completed"
    assert len(forwarded) == 1, forwarded
    status, response = forwarded[0]
    assert status == 200 and response["status"] == wanted and response["receipt"], forwarded
    return {"client": "disconnected", "upstream_status": status, "business_status": wanted}


def serve(host, port):
    if host != "127.0.0.1":
        raise ValueError("The workshop service binds to 127.0.0.1 only")

    def stop(_signum, _frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    with TemporaryDirectory(prefix="photo-readiness-") as directory:
        with serve_intake(Path(directory) / "site.sqlite", host=host, port=port) as server:
            server.serve_forever()


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("control")
    load = commands.add_parser("prepare")
    for name in ("issuer", "source", "target", "packet_id"):
        load.add_argument(name)
    load.add_argument("--apart", action="store_true")
    load.add_argument("--trial", action="store_true")
    load.add_argument("--reuse-catalog", action="store_true")
    lose = commands.add_parser("lose")
    lose.add_argument("endpoint")
    lose.add_argument("path", choices=("/reviews", "/review-handoffs"))
    start = commands.add_parser("serve")
    start.add_argument("host")
    start.add_argument("port", type=int)
    args = parser.parse_args()

    if args.command == "control":
        with TemporaryDirectory(prefix="photo-handoff-") as directory:
            root = Path(directory)
            with LocalService(serve_issue, root / "issue.sqlite") as issuer, \
                 LocalService(serve_intake, root / "alpha.sqlite") as source, \
                 LocalService(serve_intake, root / "beta.sqlite") as target:
                control(issuer.ok, source.ok, target.ok)
    elif args.command == "prepare":
        issuer = at(args.issuer)
        if not args.reuse_catalog:
            seed(issuer)
        packets = prepare(issuer, at(args.source), at(args.target), args.packet_id,
                          apart=args.apart, trial=args.trial)
        print(json.dumps(packets, ensure_ascii=False))
    elif args.command == "lose":
        print(json.dumps(lose_reply(args.endpoint, args.path, json.load(sys.stdin))))
    else:
        serve(args.host, args.port)


if __name__ == "__main__":
    main()
