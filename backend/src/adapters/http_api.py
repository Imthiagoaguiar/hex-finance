"""API HTTP local da página. Os dados ficam em backend/data/.

O "npm run dev" e o "npm run demo" do frontend já iniciam esta API. Para rodar
só ela, a partir de backend/src:  python3 -m adapters.http_api [--demo]
"""

import argparse
import base64
import json
import re
from dataclasses import asdict
from datetime import date
from enum import Enum
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Tuple

from adapters.demo import DemoLedger
from adapters.spreadsheet_files import read_tables, write_csv
from adapters.sqlite_ledger import SqliteLedgerRepository
from application.installments import plan_installments
from application.ledger import Ledger, Row
from application.ports import NotFound
from application.spreadsheet import clean_tables
from domain.services.math import RecurringExpense, Transaction, TransactionType

HOST = "127.0.0.1"
PORT = 8123
DEMO_PORT = 8124
DATA = Path(__file__).resolve().parents[2] / "data"

Body = Dict[str, Any]


def get_month(ledger: Ledger, body: Body, year: int, month: int) -> Any:
    view = ledger.month(year, month)
    rows = [
        {
            "id": row.id,
            **asdict(row.transaction),
            "installment": row.installment,
            "recurring": row.recurring,
        }
        for row in view.rows
    ]
    return {"report": asdict(view.report), "rows": rows}


def get_status(ledger: Ledger, body: Body) -> Any:
    return {"today": ledger.today()}


def post_purchase(ledger: Ledger, body: Body) -> None:
    ledger.register_purchase(**_purchase(body))


def preview_purchase(ledger: Ledger, body: Body) -> Any:
    """Mostra como ficariam as parcelas, sem salvar."""
    return [asdict(t) for t in plan_installments(**_purchase(body))]


def delete_transaction(ledger: Ledger, body: Body, id: int) -> None:
    ledger.remove_transaction(id)


def post_recurring(ledger: Ledger, body: Body) -> None:
    ledger.register_recurring(
        RecurringExpense(
            amount_cents=_integer(body, "amount_cents"),
            category=_text(body, "category"),
            start_date=_date(body, "start_date"),
        )
    )


def end_recurring(ledger: Ledger, body: Body, id: int) -> None:
    ledger.end_recurring(id, _integer(body, "year"), _integer(body, "month"))


def put_limit(ledger: Ledger, body: Body) -> None:
    limit = None if body["limit_cents"] is None else _integer(body, "limit_cents")
    ledger.set_limit(_text(body, "category"), limit)


def delete_ledger(ledger: Ledger, body: Body) -> None:
    ledger.clear()


def clean_spreadsheet(ledger: Ledger, body: Body) -> Any:
    tables = read_tables(base64.b64decode(_text(body, "content_base64"), validate=True))
    today = ledger.today()
    saved = ledger.rows_until(today.year, today.month)
    return asdict(clean_tables(tables, [row.transaction for row in saved]))


def rows_to_csv(ledger: Ledger, body: Body) -> Any:
    rows = [
        (
            _date(row, "date"),
            str(row.get("description", "")),
            _text(row, "category"),
            TransactionType(row["type"]),
            _integer(row, "amount_cents"),
        )
        for row in body["rows"]
    ]
    return {"content": write_csv(rows), "count": len(rows)}


def import_rows(ledger: Ledger, body: Body) -> None:
    transactions = [
        Transaction(
            _integer(row, "amount_cents"),
            TransactionType(row["type"]),
            _text(row, "category"),
            _date(row, "date"),
        )
        for row in body["rows"]
    ]
    ledger.register_imported(transactions)


def export_month(ledger: Ledger, body: Body, year: int, month: int) -> Any:
    return _export(list(reversed(ledger.month(year, month).rows)))


def export_until(ledger: Ledger, body: Body, year: int, month: int) -> Any:
    return _export(ledger.rows_until(year, month))


def _export(rows: List[Row]) -> Any:
    def description(row: Row) -> str:
        if row.recurring:
            return "Despesa fixa"
        return f"Parcela {row.installment}" if row.installment else ""

    lines = [
        (t.date, description(row), t.category, t.type, t.amount_cents)
        for row in rows
        for t in [row.transaction]
    ]
    return {"content": write_csv(lines), "count": len(lines)}


def reset_demo(ledger: Ledger, body: Body) -> None:
    if not isinstance(ledger, DemoLedger):  # nunca apaga dados reais
        raise NotFound("só existe no modo demonstração")
    ledger.reset()


# Os números capturados na URL viram argumentos da função.
ROUTES = [
    ("GET", r"/api/status", get_status),
    ("GET", r"/api/months/(\d{4})-(\d{2})", get_month),
    ("POST", r"/api/purchases", post_purchase),
    ("POST", r"/api/purchases/preview", preview_purchase),
    ("DELETE", r"/api/transactions/(\d+)", delete_transaction),
    ("POST", r"/api/recurring", post_recurring),
    ("POST", r"/api/recurring/(\d+)/end", end_recurring),
    ("PUT", r"/api/limits", put_limit),
    ("DELETE", r"/api/ledger", delete_ledger),
    ("POST", r"/api/data/clean", clean_spreadsheet),
    ("POST", r"/api/data/csv", rows_to_csv),
    ("POST", r"/api/data/import", import_rows),
    ("GET", r"/api/data/export/month/(\d{4})-(\d{2})", export_month),
    ("GET", r"/api/data/export/until/(\d{4})-(\d{2})", export_until),
    ("POST", r"/api/demo/reset", reset_demo),
]


def _purchase(body: Body) -> Dict[str, Any]:
    return {
        "total_cents": _integer(body, "total_cents"),
        "count": _integer(body, "count"),
        "type": TransactionType(body["type"]),
        "category": _text(body, "category"),
        "purchase_date": _date(body, "purchase_date"),
    }


def _integer(data: Body, key: str) -> int:
    value = data[key]
    if type(value) is not int:  # bool também é int em Python
        raise ValueError(f"{key} deve ser um número inteiro")
    return value


def _text(data: Body, key: str) -> str:
    value = data[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} deve ser um texto não vazio")
    return value.strip()


def _date(data: Body, key: str) -> date:
    try:
        return date.fromisoformat(data[key])
    except (TypeError, ValueError):
        raise ValueError(f"{key} deve ser uma data no formato AAAA-MM-DD") from None


def _to_json(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"tipo sem conversão para JSON: {type(value).__name__}")


class LedgerServer(ThreadingHTTPServer):
    def __init__(self, address: Tuple[str, int], ledger: Ledger) -> None:
        super().__init__(address, Handler)
        self.ledger = ledger


class Handler(BaseHTTPRequestHandler):
    server: LedgerServer

    def do_GET(self) -> None:
        self._handle()

    do_POST = do_PUT = do_DELETE = do_GET

    def _handle(self) -> None:
        raw_body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if not self._is_local_request(has_body=bool(raw_body)):
            self._send(403, {"error": "requisição recusada"})
            return
        for method, pattern, action in ROUTES:
            match = re.fullmatch(pattern, self.path)
            if match and method == self.command:
                break
        else:
            self._send(404, {"error": "rota não encontrada"})
            return
        try:
            body = json.loads(raw_body) if raw_body else {}
            result = action(self.server.ledger, body, *map(int, match.groups()))
        except NotFound as error:
            self._send(404, {"error": str(error)})
        except KeyError as error:
            self._send(400, {"error": f"campo ausente: {error.args[0]}"})
        except (ValueError, TypeError, OverflowError) as error:
            self._send(400, {"error": str(error)})
        else:
            self._send(200, result)

    def _is_local_request(self, has_body: bool) -> bool:
        """Impede que um site aberto no navegador leia ou altere os dados.

        O Host bloqueia domínios apontados para 127.0.0.1. Exigir JSON faz o navegador
        pedir uma permissão (CORS) que esta API nunca dá a outros sites.
        """
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        is_json = self.headers.get("Content-Type") == "application/json"
        needs_json = has_body or self.command == "POST"
        return host in ("127.0.0.1", "localhost") and (is_json or not needs_json)

    def log_request(self, *args: Any) -> None:
        """Não polui o terminal com uma linha por requisição."""

    def _send(self, status: int, payload: Any) -> None:
        content = json.dumps(payload, default=_to_json, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="usa dados de exemplo")
    if parser.parse_args().demo:
        port = DEMO_PORT
        ledger: Ledger = DemoLedger(SqliteLedgerRepository(DATA / "demo.db"), date.today())
    else:
        port = PORT
        ledger = Ledger(SqliteLedgerRepository(DATA / "ledger.db"))

    try:
        server = LedgerServer((HOST, port), ledger)
    except OSError:
        raise SystemExit(
            f"A porta {port} já está em uso. Feche o outro terminal do HexLedger (Ctrl+C)."
        )
    print(f"API em http://{HOST}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
