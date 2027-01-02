import base64
import json
from datetime import date
from http.client import HTTPConnection
from threading import Thread

import pytest

from adapters.http_api import Handler, LedgerServer
from adapters.sqlite_ledger import SqliteLedgerRepository
from application.ledger import Ledger


@pytest.fixture
def call(tmp_path, monkeypatch):
    monkeypatch.setattr(Handler, "log_message", lambda *args: None)
    repository = SqliteLedgerRepository(tmp_path / "ledger.db")
    server = LedgerServer(("127.0.0.1", 0), Ledger(repository, lambda: date(2026, 2, 10)))
    Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()

    def send(method, path, body=None, headers=None):
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        content = None if body is None else json.dumps(body)
        connection.request(
            method, path, content, headers or {"Content-Type": "application/json"}
        )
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
RENT = {"amount_cents": 210_000, "category": "Aluguel", "start_date": "2026-01-31"}


def test_register_query_and_remove(call):
    assert call("POST", "/api/purchases", PURCHASE)[0] == 200
    assert call("POST", "/api/recurring", RENT)[0] == 200
    assert call("PUT", "/api/limits", {"category": "Lazer", "limit_cents": 3_000})[0] == 200

    status, month = call("GET", "/api/months/2026-02")
    assert status == 200
    assert month["report"]["expenses_cents"] == 3_333 + 210_000
    assert month["report"]["categories"][1]["status"] == "ESTOURADO"
    rent = next(row for row in month["rows"] if row["recurring"])
    lazer = next(row for row in month["rows"] if not row["recurring"])
    assert lazer == {
        "id": lazer["id"],
        "amount_cents": 3_333,
        "type": "EXPENSE",
        "category": "Lazer",
        "date": "2026-02-28",
        "is_fixed": True,
        "installment": "2/3",
        "recurring": None,
    }

    assert call("DELETE", f"/api/transactions/{lazer['id']}")[0] == 200
    end = {"year": 2026, "month": 2}
    assert call("POST", f"/api/recurring/{rent['id']}/end", end)[0] == 200
    assert call("GET", "/api/months/2026-02")[1]["rows"] == []
    assert len(call("GET", "/api/months/2026-01")[1]["rows"]) == 2
    assert call("DELETE", "/api/ledger")[0] == 200
    assert call("GET", "/api/months/2026-01")[1]["rows"] == []


@pytest.mark.parametrize(
    "path, valid, change",
    [
        ("/api/purchases", PURCHASE, {"total_cents": 2}),
        ("/api/purchases", PURCHASE, {"total_cents": 10.5}),
        ("/api/purchases", PURCHASE, {"total_cents": 2**70}),
        ("/api/purchases", PURCHASE, {"count": 0}),
        ("/api/purchases", PURCHASE, {"count": True}),
        ("/api/purchases", PURCHASE, {"type": "OUTRO"}),
        ("/api/purchases", PURCHASE, {"category": " "}),
        ("/api/purchases", PURCHASE, {"purchase_date": "31/01/2026"}),
        ("/api/recurring", RENT, {"amount_cents": 0}),
        ("/api/recurring", RENT, {"amount_cents": 10.5}),
        ("/api/recurring", RENT, {"category": ""}),
        ("/api/recurring", RENT, {"start_date": None}),
    ],
)
def test_invalid_input_returns_400_and_saves_nothing(call, path, valid, change):
    status, response = call("POST", path, {**valid, **change})
    assert status == 400
    assert response["error"]
    assert call("GET", "/api/months/2026-02")[1]["rows"] == []


def test_status_and_preview_do_not_save(call):
    assert call("GET", "/api/status") == (200, {"today": "2026-02-10"})
    status, installments = call("POST", "/api/purchases/preview", PURCHASE)
    assert status == 200
    assert [i["amount_cents"] for i in installments] == [3_334, 3_333, 3_333]
    assert installments[1]["date"] == "2026-02-28"
    assert call("GET", "/api/months/2026-02")[1]["rows"] == []


def test_other_errors(call):
    assert call("POST", "/api/purchases", {})[0] == 400
    assert call("GET", "/api/months/2026-13")[0] == 400
    assert call("GET", "/api/nada")[0] == 404
    assert call("DELETE", "/api/transactions/1")[0] == 404
    assert call("POST", "/api/recurring/1/end", {"year": 2026, "month": 1})[0] == 404


def test_demo_reset_never_erases_real_data(call):
    call("POST", "/api/purchases", PURCHASE)
    assert call("POST", "/api/demo/reset")[0] == 404
    assert len(call("GET", "/api/months/2026-02")[1]["rows"]) == 1


def test_requests_from_other_sites_are_refused(call):
    plain = {"Content-Type": "text/plain"}
    assert call("POST", "/api/purchases", PURCHASE, plain)[0] == 403
    assert call("GET", "/api/months/2026-01", headers={"Host": "site.com"})[0] == 403
    assert call("GET", "/api/months/2026-01")[1]["rows"] == []


def test_clean_import_and_export_a_spreadsheet(call):
    def clean(text):
        content = base64.b64encode(text.encode()).decode()
        return call("POST", "/api/data/clean", {"content_base64": content})

    call("POST", "/api/recurring", RENT)
    status, result = clean(
        "Data;Descrição;Categoria;Valor\n"
        "3/2/26;CINEMA;lazer;-50\n28/02/2026;Aluguel;aluguel;-2.100,00\nhoje;Erro;;-1\n"
    )
    assert status == 200
    [cinema, rent] = result["rows"]
    assert (cinema["date"], cinema["category"], cinema["type"]) == ("2026-02-03", "Lazer", "EXPENSE")
    assert rent["warning"] == "Já está no painel"
    assert result["rejected"][0]["line"] == 4

    csv = call("POST", "/api/data/csv", {"rows": [cinema]})[1]
    assert csv["content"].endswith("03/02/2026;Cinema;Lazer;Despesa;-50,00\r\n")

    assert call("POST", "/api/data/import", {"rows": [cinema]})[0] == 200
    exported = call("GET", "/api/data/export/month/2026-02")[1]
    assert exported["count"] == 2
    assert all(row["warning"] == "Já está no painel" for row in clean(exported["content"])[1]["rows"])
    assert call("GET", "/api/data/export/until/2026-02")[1]["count"] == 3  # aluguel de janeiro


def test_import_saves_everything_or_nothing(call):
    good = {"date": "2026-02-03", "category": "Lazer", "type": "EXPENSE", "amount_cents": 100}
    for bad in ({"amount_cents": 0}, {"amount_cents": 1.5}, {"type": "X"}, {"date": "3/2/26"}, {"category": " "}):
        assert call("POST", "/api/data/import", {"rows": [good, {**good, **bad}]})[0] == 400
    assert call("GET", "/api/months/2026-02")[1]["rows"] == []


def test_unreadable_file_is_a_friendly_error(call):
    status, body = call("POST", "/api/data/clean", {"content_base64": base64.b64encode(b"nada").decode()})
    assert status == 400
    assert "Data e Valor" in body["error"]
