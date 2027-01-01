import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

from adapters.http_api import Handler


@pytest.fixture(scope="module")
def post():
    Handler.log_message = lambda *args: None
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()

    def send(path, body):
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        connection.request("POST", path, json.dumps(body))
        response = connection.getresponse()
        return response.status, json.loads(response.read())

    yield send
    server.shutdown()
    server.server_close()


PURCHASE = {
    "total_cents": 10_000,
    "count": 3,
    "type": "EXPENSE",
    "category": "Lazer",
    "purchase_date": "2026-01-31",
}


RENT = {
    "amount_cents": 210_000,
    "category": "Aluguel",
    "start_date": "2026-01-31",
    "ends_before": None,
}


def test_installments_then_report(post):
    status, transactions = post("/api/installments", PURCHASE)
    assert status == 200
    assert transactions[0] == {
        "amount_cents": 3_334,
        "type": "EXPENSE",
        "category": "Lazer",
        "date": "2026-01-31",
        "is_fixed": True,
    }

    status, report = post(
        "/api/report",
        {
            "transactions": transactions,
            "recurring": [RENT],
            "limits": {"Lazer": 3_000},
            "year": 2026,
            "month": 2,
        },
    )
    assert status == 200
    assert report["expenses_cents"] == 3_333 + 210_000
    assert report["recurring_dates"] == ["2026-02-28"]
    assert report["categories"][1]["status"] == "ESTOURADO"


@pytest.mark.parametrize(
    "change",
    [
        {"total_cents": 2},
        {"total_cents": 10.5},
        {"count": 0},
        {"count": True},
        {"type": "OUTRO"},
        {"category": " "},
        {"purchase_date": "31/01/2026"},
    ],
)
def test_invalid_input_returns_400(post, change):
    status, body = post("/api/installments", {**PURCHASE, **change})
    assert status == 400
    assert body["error"]


@pytest.mark.parametrize(
    "change",
    [
        {"amount_cents": 0},
        {"amount_cents": 10.5},
        {"category": ""},
        {"start_date": None},
        {"ends_before": "nunca"},
    ],
)
def test_invalid_recurring_expense_returns_400(post, change):
    body = {
        "transactions": [],
        "recurring": [{**RENT, **change}],
        "limits": {},
        "year": 2026,
        "month": 2,
    }
    status, response = post("/api/report", body)
    assert status == 400
    assert response["error"]


def test_missing_field_and_unknown_route(post):
    assert post("/api/installments", {})[0] == 400
    assert post("/api/nada", {})[0] == 404
