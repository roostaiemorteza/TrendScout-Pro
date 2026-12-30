import csv
import io
import json
import re
import unicodedata
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import PureWindowsPath
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from trendscout_pro.domain.errors import DomainValidationError
from trendscout_pro.domain.validation import MONEY_FIELDS, RATE_FIELDS
from .database import ImportBatch, Marketplace, Product
from .products import save_product
from .schemas import ProductData

MAX_UPLOAD = 10 * 1024 * 1024
MAX_ROWS = 20000
MAX_COLUMNS = 100
MAX_UNCOMPRESSED = 64 * 1024 * 1024
FIELDS = tuple(ProductData.model_fields)
REQUIRED = tuple(field for field in FIELDS if field != "quantity_sold")
ALIASES = {
    "sku": ("SKU", "Stock Code", "Stok Kodu", "Ürün Kodu"),
    "product_name": ("Product Name", "Product", "Ürün Adı"),
    "marketplace": ("Marketplace", "Platform", "Pazaryeri", "Pazar Yeri"),
    "category": ("Category", "Kategori"),
    "selling_price_gross": ("Selling Price", "Gross Selling Price", "Satış Fiyatı", "KDV Dahil Satış Fiyatı"),
    "purchase_cost_net": ("Purchase Cost", "Product Cost", "Alış Fiyatı", "Ürün Maliyeti"),
    "shipping_cost_net": ("Shipping Cost", "Kargo Ücreti", "Kargo Maliyeti"),
    "packaging_cost_net": ("Packaging Cost", "Paketleme Maliyeti"),
    "other_cost_net": ("Other Cost", "Diğer Giderler"),
    "vat_rate": ("VAT Rate", "KDV", "KDV Oranı"),
    "commission_rate": ("Commission", "Commission Rate", "Komisyon", "Komisyon Oranı"),
    "target_margin": ("Target Margin", "Hedef Marj", "Hedef Kar Marjı", "Hedef Kâr Marjı"),
    "quantity_sold": ("Quantity Sold", "Satış Adedi"),
}


def normalize(value):
    value = str(value).translate(str.maketrans({"İ": "i", "I": "ı"})).casefold()
    value = unicodedata.normalize("NFKD", value)
    return "".join(character for character in value if not unicodedata.combining(character) and character.isalnum()).replace("ı", "i")


def suggest_mapping(columns):
    suggestions = {}
    conflicts = {}
    for field in FIELDS:
        aliases = {normalize(field), *(normalize(alias) for alias in ALIASES.get(field, ()))}
        matches = [index for index, heading in enumerate(columns) if normalize(heading) in aliases]
        if len(matches) == 1:
            suggestions[field] = matches[0]
        elif len(matches) > 1:
            conflicts[field] = matches
    return suggestions, conflicts


def parse_number(value, locale, rate=False, percentage_points=False):
    text = str(value).strip()
    if not text or len(text) > 128:
        raise ValueError("Provide a numeric value.")
    percent = text.startswith("%") or text.endswith("%")
    if percent:
        text = text.strip("% ")
        if not rate:
            raise ValueError("Percent signs are only valid for rate fields.")
    if locale not in ("tr", "en"):
        raise ValueError("Choose the tr or en numeric format.")
    decimal_separator, grouping = (",", ".") if locale == "tr" else (".", ",")
    escaped_decimal, escaped_group = re.escape(decimal_separator), re.escape(grouping)
    pattern = rf"[+-]?(?:\d+|\d{{1,3}}(?:{escaped_group}\d{{3}})+)(?:{escaped_decimal}\d+)?"
    if not re.fullmatch(pattern, text):
        raise ValueError("Use the selected numeric format without ambiguous separators.")
    try:
        result = Decimal(text.replace(grouping, "").replace(decimal_separator, "."))
    except InvalidOperation as exc:
        raise ValueError("Provide a valid decimal number.") from exc
    if percent or (rate and percentage_points):
        result /= Decimal(100)
    return str(result)


def decode_csv(content):
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return content.decode("cp1254")
        except UnicodeDecodeError as exc:
            raise ValueError("Use UTF-8 or Windows-1254 text.") from exc


def parse_file(content, filename):
    extension = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if extension == "csv":
        text = decode_csv(content)
        if "\x00" in text:
            raise ValueError("CSV contains invalid binary content.")
        try:
            dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
            reader = csv.reader(io.StringIO(text, newline=""), dialect, strict=True)
            rows = []
            for row in reader:
                if len(rows) > MAX_ROWS or len(row) > MAX_COLUMNS:
                    raise ValueError("The file exceeds the row or column limit.")
                rows.append([{"value": cell, "type": "text"} for cell in row])
        except csv.Error as exc:
            raise ValueError("CSV structure or delimiter is invalid.") from exc
    elif extension == "xlsx":
        rows = parse_xlsx(content)
    else:
        raise ValueError("Only CSV and XLSX files are supported.")
    if not rows or not rows[0] or len(rows[0]) > MAX_COLUMNS:
        raise ValueError("The file must contain between 1 and 100 column headings.")
    if len(rows) - 1 > MAX_ROWS or any(len(row) > MAX_COLUMNS for row in rows):
        raise ValueError("The file exceeds the row or column limit.")
    if any(cell["type"] == "formula" for cell in rows[0]):
        raise ValueError("Column headings cannot contain formulas.")
    return extension, [str(cell["value"] or "").strip() for cell in rows[0]], rows[1:]


def parse_xlsx(content):
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
        entries = archive.infolist()
        names = [item.filename for item in entries]
        if len(entries) > 2000 or len(names) != len(set(names)) or sum(item.file_size for item in entries) > MAX_UNCOMPRESSED:
            raise ValueError("XLSX archive exceeds safe expansion limits.")
        if any(item.flag_bits & 1 or item.filename.startswith("/") or ".." in item.filename.split("/") or (item.file_size > 1024 * 1024 and item.file_size > max(1, item.compress_size) * 200) for item in entries):
            raise ValueError("XLSX archive contains unsafe entries.")
        if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names or any(name.startswith("xl/externalLinks/") or name.endswith("vbaProject.bin") for name in names):
            raise ValueError("XLSX archive is invalid or contains external links or macros.")
        from defusedxml import ElementTree
        from defusedxml.common import DefusedXmlException
        from xml.etree.ElementTree import ParseError
        for item in entries:
            if item.filename.endswith((".xml", ".rels")):
                try:
                    tree = ElementTree.fromstring(archive.read(item))
                except (DefusedXmlException, ParseError) as exc:
                    raise ValueError("Workbook contains unsafe or malformed XML.") from exc
                if item.filename.endswith(".rels") and any(element.attrib.get("TargetMode", "").lower() == "external" for element in tree.iter()):
                    raise ValueError("External workbook relationships are not supported.")
                if item.filename == "[Content_Types].xml" and any("macroenabled" in element.attrib.get("ContentType", "").lower() for element in tree.iter()):
                    raise ValueError("Macro-enabled workbooks are not supported.")
        from openpyxl import load_workbook
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            if len(workbook.worksheets) > 50:
                raise ValueError("The workbook exceeds the worksheet limit.")
            worksheet = next((sheet for sheet in workbook.worksheets if sheet.sheet_state == "visible"), None)
            if worksheet is None:
                raise ValueError("Workbook has no visible worksheet.")
            if worksheet.max_column and worksheet.max_column > MAX_COLUMNS:
                raise ValueError("The worksheet exceeds the column limit.")
            if worksheet.max_row and worksheet.max_row > MAX_ROWS + 1:
                raise ValueError("The worksheet exceeds the row limit.")
            sheet_path = worksheet._worksheet_path
            xml_sheet = ElementTree.fromstring(archive.read(sheet_path))
            numeric_cells = {}
            for element in xml_sheet.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c"):
                if element.get("t", "n") == "n":
                    value_node = element.find("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}v")
                    if value_node is not None and value_node.text is not None:
                        numeric_cells[element.get("r")] = value_node.text
            rows = []
            for row in worksheet.iter_rows():
                if len(rows) > MAX_ROWS or len(row) > MAX_COLUMNS:
                    raise ValueError("The file exceeds the row or column limit.")
                cells = []
                for cell in row:
                    value = cell.value
                    cell_type = "formula" if cell.data_type == "f" else "number" if isinstance(value, (float, int)) and not isinstance(value, bool) else "text"
                    if cell_type == "number":
                        raw = numeric_cells.get(cell.coordinate)
                        if raw is None or len(raw) > 128:
                            raise ValueError("A numeric cell has no reliable source value.")
                        try:
                            numeric = Decimal(raw)
                            if not numeric.is_finite() or abs(numeric.adjusted()) > 100:
                                raise ValueError("Numeric cell value is outside supported bounds.")
                            value = format(numeric, "f")
                        except InvalidOperation as exc:
                            raise ValueError("Numeric cell contains an invalid decimal.") from exc
                    cells.append({"value": str(value) if value is not None else "", "type": cell_type})
                rows.append(cells)
            return rows
        finally:
            workbook.close()
    except (zipfile.BadZipFile, OSError, KeyError, ValueError) as exc:
        raise ValueError("Invalid or unsafe XLSX workbook: " + str(exc)) from exc


class MappingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mapping: dict[str, int] = Field(default_factory=dict)
    defaults: dict[str, str] = Field(default_factory=dict)
    number_format: str = Field(default="en", pattern="^(en|tr)$")
    percentage_points: list[str] = Field(default_factory=list)


class ConfirmRequest(BaseModel):
    policy: str = Field(pattern="^(INSERT_ONLY|UPDATE_EXISTING|SKIP_EXISTING)$")
    import_valid_only: bool = False


def validate_mapping(config, columns):
    if any(field not in FIELDS or index < 0 or index >= len(columns) for field, index in config.mapping.items()):
        raise ValueError("Mapping contains an unknown field or column index.")
    if len(set(config.mapping.values())) != len(config.mapping):
        raise ValueError("A source column cannot map to multiple fields.")
    if any(field not in FIELDS for field in config.defaults) or any(field not in RATE_FIELDS for field in config.percentage_points):
        raise ValueError("Defaults or percentage-point fields are invalid.")


def evaluate(payload, config, session):
    validate_mapping(config, payload["columns"])
    missing = [field for field in REQUIRED if field not in config.mapping and field not in config.defaults]
    existing = set(session.execute(select(Marketplace.name, Product.sku).join(Product)).all())
    seen = set()
    previews = []
    all_errors = []
    valid_data = []
    for number, cells in enumerate(payload["rows"], start=2):
        if not any(str(cell["value"]).strip() or cell["type"] == "formula" for cell in cells):
            continue
        data = dict(config.defaults)
        errors = []
        warnings = []
        for field, index in config.mapping.items():
            cell = cells[index] if index < len(cells) else {"value": "", "type": "text"}
            value = cell["value"]
            if cell["type"] == "formula":
                errors.append({"row": number, "field": field, "code": "formula", "message": "Replace the formula with a literal value."})
            elif field == "sku" and cell["type"] == "number":
                errors.append({"row": number, "field": field, "code": "numeric_sku", "message": "Store SKU as text; leading zeros may have been lost."})
            else:
                data[field] = value
        for field in MONEY_FIELDS + RATE_FIELDS:
            if field in data:
                try:
                    index = config.mapping.get(field)
                    is_excel_number = index is not None and index < len(cells) and cells[index]["type"] == "number"
                    data[field] = parse_number(data[field], "en" if is_excel_number else config.number_format, field in RATE_FIELDS, field in config.percentage_points)
                except ValueError as exc:
                    errors.append({"row": number, "field": field, "code": "numeric", "message": str(exc)})
        if data.get("quantity_sold", "") == "":
            data["quantity_sold"] = None
        elif isinstance(data.get("quantity_sold"), str) and data["quantity_sold"].isdigit():
            data["quantity_sold"] = int(data["quantity_sold"])
        duplicate = False
        conflict = False
        product_data = None
        if not missing and not errors:
            try:
                product_data = ProductData.model_validate(data)
                domain = product_data.domain()
                identity = domain.identity
                duplicate = identity in seen
                seen.add(identity)
                conflict = identity in existing
                if duplicate:
                    errors.append({"row": number, "field": "sku", "code": "duplicate", "message": "Duplicate marketplace and SKU in this file."})
            except ValidationError as exc:
                errors.extend({"row": number, "field": str(issue["loc"][0]), "code": issue["type"], "message": issue["msg"]} for issue in exc.errors())
            except DomainValidationError as exc:
                errors.extend({"row": number, "field": issue.field, "code": issue.code, "message": issue.message} for issue in exc.issues)
        if product_data is not None and not errors:
            valid_data.append((number, product_data))
        for error in errors:
            index = config.mapping.get(error["field"])
            if index is not None and index < len(cells):
                cell = cells[index]
                error["original_value"] = "[formula]" if cell["type"] == "formula" else str(cell["value"])[:200]
        all_errors.extend(errors)
        values = ["[formula]" if cell["type"] == "formula" else str(cell["value"]) for cell in cells[:len(payload["columns"])]]
        previews.append({"row": number, "values": values, "valid": not errors and not missing, "duplicate": duplicate, "existing_conflict": conflict, "errors": errors, "warnings": warnings})
    return {"columns": payload["columns"], "suggested_mappings": payload["suggestions"], "mapping_conflicts": payload["conflicts"], "missing_required_mappings": missing, "total_rows": len(previews), "valid_rows": sum(item["valid"] for item in previews), "invalid_rows": sum(not item["valid"] for item in previews), "duplicate_rows": sum(item["duplicate"] for item in previews), "existing_product_conflicts": sum(item["existing_conflict"] for item in previews), "row_preview": previews[:100], "errors": all_errors}, valid_data


def router_for(get_session):
    router = APIRouter(prefix="/api/v1/imports", tags=["Imports"])

    def get_batch(session, batch_id):
        batch = session.get(ImportBatch, batch_id)
        if batch is None:
            raise HTTPException(404, "Import batch not found.")
        if batch.status == "PREVIEW" and batch.created_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc) - timedelta(days=7):
            raise HTTPException(410, "Import preview expired. Upload the file again.")
        return batch

    def render(batch, session):
        payload = json.loads(batch.payload)
        report, _rows = evaluate(payload, MappingRequest.model_validate(payload["config"]), session)
        return {"batch_id": batch.id, "filename": batch.filename, "format": batch.format, "status": batch.status, "config": payload["config"], **report}

    @router.post("/preview")
    async def preview(file: UploadFile = File(...), number_format: str = Form("en"), session: Session = Depends(get_session)):
        content = await file.read(MAX_UPLOAD + 1)
        if len(content) > MAX_UPLOAD:
            raise HTTPException(413, "Upload exceeds 10 MiB.")
        filename = PureWindowsPath((file.filename or "upload").replace("/", "\\")).name[:255]
        try:
            format_name, columns, rows = parse_file(content, filename)
            suggestions, conflicts = suggest_mapping(columns)
            config = MappingRequest(mapping=suggestions, number_format=number_format)
            payload = {"columns": columns, "rows": rows, "suggestions": suggestions, "conflicts": conflicts, "config": config.model_dump()}
            batch = ImportBatch(id=uuid4().hex, filename=filename, format=format_name, status="PREVIEW", payload=json.dumps(payload, ensure_ascii=False))
            session.execute(delete(ImportBatch).where(ImportBatch.status == "PREVIEW", ImportBatch.created_at < datetime.now(timezone.utc) - timedelta(days=7)))
            session.add(batch)
            session.flush()
            result = render(batch, session)
            session.commit()
            return result
        except ImportError as exc:
            raise HTTPException(503, "Excel import requires the declared openpyxl and defusedxml dependencies.") from exc
        except (ValueError, ValidationError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/{batch_id}/mapping")
    def mapping(batch_id: str, config: MappingRequest, session: Session = Depends(get_session)):
        batch = get_batch(session, batch_id)
        if batch.status != "PREVIEW":
            raise HTTPException(409, "Only unconfirmed previews can be mapped.")
        payload = json.loads(batch.payload)
        validate_mapping(config, payload["columns"])
        payload["config"] = config.model_dump()
        batch.payload = json.dumps(payload, ensure_ascii=False)
        result = render(batch, session)
        session.commit()
        return result

    @router.post("/{batch_id}/confirm")
    def confirm(batch_id: str, request: ConfirmRequest, session: Session = Depends(get_session)):
        batch = get_batch(session, batch_id)
        claimed = session.execute(update(ImportBatch).where(ImportBatch.id == batch_id, ImportBatch.status == "PREVIEW").values(status="CONFIRMING"))
        if claimed.rowcount != 1:
            raise HTTPException(409, "This batch has already been confirmed.")
        payload = json.loads(batch.payload)
        report, rows = evaluate(payload, MappingRequest.model_validate(payload["config"]), session)
        if not report["total_rows"]:
            raise HTTPException(422, "The file contains no product rows.")
        if report["missing_required_mappings"] or (report["invalid_rows"] and not request.import_valid_only):
            raise HTTPException(422, "Resolve required mappings and errors or explicitly import valid rows only.")
        if not rows:
            raise HTTPException(422, "The file contains no valid product rows.")
        if request.policy == "INSERT_ONLY" and report["existing_product_conflicts"]:
            raise HTTPException(409, "Existing products conflict; choose an explicit conflict policy.")
        inserted = updated = skipped = 0
        for _number, data in rows:
            market, sku = data.domain().identity
            product = session.scalar(select(Product).join(Marketplace).where(Marketplace.name == market, Product.sku == sku))
            if product and request.policy == "SKIP_EXISTING":
                skipped += 1
                continue
            save_product(session, data, product)
            if product:
                updated += 1
            else:
                inserted += 1
        session.execute(update(ImportBatch).where(ImportBatch.id == batch_id).values(status="CONFIRMED"))
        session.commit()
        return {"batch_id": batch_id, "inserted": inserted, "updated": updated, "skipped": skipped}

    @router.get("")
    def history(session: Session = Depends(get_session)):
        batches = session.scalars(select(ImportBatch).order_by(ImportBatch.created_at.desc()).limit(100)).all()
        return {"items": [{"batch_id": batch.id, "filename": batch.filename, "status": batch.status, "created_at": batch.created_at.isoformat()} for batch in batches]}

    @router.get("/{batch_id}")
    def detail(batch_id: str, session: Session = Depends(get_session)):
        return render(get_batch(session, batch_id), session)

    @router.get("/{batch_id}/errors")
    def errors(batch_id: str, session: Session = Depends(get_session)):
        return {"errors": render(get_batch(session, batch_id), session)["errors"]}

    return router
