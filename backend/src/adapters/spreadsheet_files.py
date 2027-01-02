"""Lê planilhas do Excel (.xlsx) e CSV, e escreve CSV que o Excel abre direto."""

import csv
import io
import posixpath
import re
import zipfile
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple
from xml.etree import ElementTree

from application.spreadsheet import TYPE_NAMES, Cell, format_cents
from domain.services.math import TransactionType

MAX_UNPACKED_BYTES = 100 * 1024 * 1024
MAX_COLUMNS = 200
# Formatos de data que já vêm no Excel, sem descrição dentro do arquivo.
BUILT_IN_DATE_FORMATS = {*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59)}

CsvRow = Tuple[date, str, str, TransactionType, int]


def read_tables(content: bytes) -> List[List[List[Cell]]]:
    """Uma tabela por aba; o formato é reconhecido pelo conteúdo, não pelo nome."""
    if content.startswith(b"PK"):
        try:
            return _read_xlsx(content)
        except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, IndexError):
            raise ValueError("não consegui ler este arquivo do Excel") from None
    if content.startswith(b"\xd0\xcf\x11\xe0"):
        raise ValueError(
            "este é o formato antigo do Excel (.xls) ou tem senha; salve como .xlsx e tente de novo"
        )
    return [_read_csv(content)]


def write_csv(rows: Iterable[CsvRow]) -> str:
    """Ponto e vírgula, vírgula decimal e BOM: o que o Excel em português espera."""
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
    writer.writerow(["Data", "Descrição", "Categoria", "Tipo", "Valor"])
    for day, description, category, type, cents in rows:
        signed = cents if type is TransactionType.INCOME else -cents
        writer.writerow(
            [
                day.strftime("%d/%m/%Y"),
                _safe_text(description),
                _safe_text(category),
                TYPE_NAMES[type],
                format_cents(signed),
            ]
        )
    return "\ufeff" + output.getvalue()


def _safe_text(text: str) -> str:
    """Impede que o Excel execute um texto como fórmula."""
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def _read_csv(content: bytes) -> List[List[Cell]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")  # CSV salvo pelo Excel no Windows
    if "\0" in text:
        raise ValueError("formato não reconhecido; use .xlsx ou .csv")

    def parse(delimiter: str) -> List[List[Cell]]:
        return [list(row) for row in csv.reader(io.StringIO(text), delimiter=delimiter)]

    try:
        # O separador certo é o que divide mais linhas em várias colunas.
        return max(
            (parse(delimiter) for delimiter in ";\t,"),
            key=lambda table: sum(len(row) >= 2 for row in table),
        )
    except csv.Error:
        raise ValueError("não consegui ler este CSV") from None


# --- Excel: um .xlsx é um zip com arquivos XML ---


def _read_xlsx(content: bytes) -> List[List[List[Cell]]]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        if sum(file.file_size for file in archive.infolist()) > MAX_UNPACKED_BYTES:
            raise ValueError("a planilha é grande demais")
        workbook = _xml(archive, "xl/workbook.xml")
        properties = workbook.find("{*}workbookPr")
        from_1904 = properties is not None and properties.get("date1904") in ("1", "true")
        strings = _shared_strings(archive)
        date_styles = _date_styles(archive)
        return [
            _read_sheet(_xml(archive, path), strings, date_styles, from_1904)
            for path in _sheet_paths(archive, workbook)
        ]


def _xml(archive: zipfile.ZipFile, path: str) -> ElementTree.Element:
    return ElementTree.fromstring(archive.read(path))


def _sheet_paths(archive: zipfile.ZipFile, workbook: ElementTree.Element) -> List[str]:
    targets = {
        relation.get("Id"): relation.get("Target", "")
        for relation in _xml(archive, "xl/_rels/workbook.xml.rels")
    }
    paths = []
    for sheet in workbook.iterfind("{*}sheets/{*}sheet"):
        id = next(value for name, value in sheet.attrib.items() if name.endswith("}id"))
        path = posixpath.normpath(posixpath.join("/xl", targets[id])).lstrip("/")
        if "worksheets/" in path:  # ignora abas que são só gráfico
            paths.append(path)
    return paths


def _shared_strings(archive: zipfile.ZipFile) -> List[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    return [_joined_text(item) for item in _xml(archive, "xl/sharedStrings.xml").iterfind("{*}si")]


def _joined_text(item: ElementTree.Element) -> str:
    """Um texto com trechos em negrito, por exemplo, vem dividido em partes."""
    parts = item.findall("{*}t") + item.findall("{*}r/{*}t")
    return "".join(part.text or "" for part in parts)


def _date_styles(archive: zipfile.ZipFile) -> Set[int]:
    """Posições dos estilos de data: no Excel, data é um número com formato de data."""
    if "xl/styles.xml" not in archive.namelist():
        return set()
    styles = _xml(archive, "xl/styles.xml")
    custom: Dict[int, str] = {
        int(f.get("numFmtId", 0)): f.get("formatCode", "")
        for f in styles.iterfind("{*}numFmts/{*}numFmt")
    }

    def is_date(format_id: int) -> bool:
        if format_id not in custom:
            return format_id in BUILT_IN_DATE_FORMATS
        code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", custom[format_id])  # textos e cores
        return re.search(r"[dy]", code, re.IGNORECASE) is not None

    return {
        index
        for index, style in enumerate(styles.iterfind("{*}cellXfs/{*}xf"))
        if is_date(int(style.get("numFmtId", 0)))
    }


def _read_sheet(
    sheet: ElementTree.Element, strings: Sequence[str], date_styles: Set[int], from_1904: bool
) -> List[List[Cell]]:
    table: List[List[Cell]] = []
    for row in sheet.iterfind("{*}sheetData/{*}row"):
        number = int(row.get("r", len(table) + 1))
        # O Excel pula linhas vazias; repô-las mantém o número igual ao da planilha.
        table.extend([] for _ in range(min(number, 1_048_576) - len(table) - 1))
        cells: List[Cell] = []
        for cell in row.iterfind("{*}c"):
            column = _column_index(cell.get("r"), default=len(cells))
            if column >= MAX_COLUMNS:
                break
            cells.extend([None] * (column - len(cells)))
            cells.append(_cell_value(cell, strings, date_styles, from_1904))
        table.append(cells)
    return table


def _column_index(reference: Optional[str], default: int) -> int:
    """"C7" vira 2."""
    letters = re.match(r"[A-Z]+", reference or "")
    if letters is None:
        return default
    index = 0
    for letter in letters[0]:
        index = index * 26 + ord(letter) - ord("A") + 1
    return index - 1


def _cell_value(
    cell: ElementTree.Element, strings: Sequence[str], date_styles: Set[int], from_1904: bool
) -> Cell:
    kind = cell.get("t", "n")
    if kind == "inlineStr":
        inline = cell.find("{*}is")
        return None if inline is None else _joined_text(inline)
    text = cell.findtext("{*}v")
    if text is None:
        return None
    if kind == "s":
        return strings[int(text)]
    if kind != "n":  # texto de fórmula, erro, booleano ou data ISO
        return text
    try:
        number = Decimal(text)
    except InvalidOperation:
        return text
    if int(cell.get("s", 0)) in date_styles:
        epoch = date(1904, 1, 1) if from_1904 else date(1899, 12, 30)
        try:
            return epoch + timedelta(days=int(number))
        except OverflowError:
            return text
    return number
