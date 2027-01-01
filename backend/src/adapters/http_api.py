"""API HTTP local para a página de testes. Não guarda nada: recebe os dados e calcula.

Rodar a partir de backend/src:  python3 -m adapters.http_api
"""

import json
from dataclasses import asdict
from datetime import date
from enum import Enum
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict

from application.installments import plan_installments
from application.monthly_report import build_monthly_report
from domain.services.math import RecurringExpense, Transaction, TransactionType

HOST = "127.0.0.1"
PORT = 8123


def post_installments(body: Dict[str, Any]) -> Any:
    transactions = plan_installments(
        total_cents=_integer(body, "total_cents"),
        count=_integer(body, "count"),
        type=TransactionType(body["type"]),
        category=_text(body, "category"),
        purchase_date=_date(body, "purchase_date"),
    )
    return [asdict(t) for t in transactions]


def post_report(body: Dict[str, Any]) -> Any:
    transactions = [
        Transaction(
            amount_cents=_integer(item, "amount_cents"),
            type=TransactionType(item["type"]),
            category=_text(item, "category"),
            date=_date(item, "date"),
            is_fixed=_boolean(item, "is_fixed"),
        )
        for item in body["transactions"]
    ]
    recurring = [
        RecurringExpense(
            amount_cents=_integer(item, "amount_cents"),
            category=_text(item, "category"),
            start_date=_date(item, "start_date"),
            ends_before=None
            if item["ends_before"] is None
            else _date(item, "ends_before"),
        )
        for item in body["recurring"]
    ]
    limits = {category: _integer(body["limits"], category) for category in body["limits"]}
    report = build_monthly_report(
        transactions,
        limits,
        _integer(body, "year"),
        _integer(body, "month"),
        today=date.today(),
        recurring=recurring,
    )
    return asdict(report)


ROUTES: Dict[str, Callable[[Dict[str, Any]], Any]] = {
    "/api/installments": post_installments,
    "/api/report": post_report,
}


def _integer(data: Dict[str, Any], key: str) -> int:
    value = data[key]
    if type(value) is not int:  # bool também é int em Python
        raise ValueError(f"{key} deve ser um número inteiro")
    return value


def _boolean(data: Dict[str, Any], key: str) -> bool:
    value = data[key]
    if not isinstance(value, bool):
        raise ValueError(f"{key} deve ser verdadeiro ou falso")
    return value


def _text(data: Dict[str, Any], key: str) -> str:
    value = data[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} deve ser um texto não vazio")
    return value.strip()


def _date(data: Dict[str, Any], key: str) -> date:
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


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw_body = self.rfile.read(length)
        route = ROUTES.get(self.path)
        if route is None:
            self._send(404, {"error": "rota não encontrada"})
            return
        try:
            result = route(json.loads(raw_body))
        except KeyError as error:
            self._send(400, {"error": f"campo ausente: {error.args[0]}"})
        except (ValueError, TypeError) as error:
            self._send(400, {"error": str(error)})
        else:
            self._send(200, result)

    def _send(self, status: int, payload: Any) -> None:
        content = json.dumps(payload, default=_to_json, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"API de testes em http://{HOST}:{PORT} (Ctrl+C para parar)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
