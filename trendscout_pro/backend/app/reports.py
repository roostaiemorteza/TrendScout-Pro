import csv
import io
import json
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import Marketplace, PricingScenario, Product
from .products import pricing_response, to_data
from .schemas import ProductData

HEADERS = list(ProductData.model_fields)
SHEETS = ("Executive Summary", "Product Analysis", "Pricing Recommendations", "Loss Making Products", "Data Quality", "Assumptions")


def literal(value):
    text = str(value)
    return "'" + text if text.startswith(("\t", "\r", "\n")) or text.lstrip().startswith(("=", "+", "-", "@")) else text


def csv_content(rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(HEADERS)
    for data in rows:
        values = data.model_dump(mode="json")
        writer.writerow([literal(values[field]) if field in ("sku", "product_name", "marketplace", "category") else values[field] for field in HEADERS])
    return output.getvalue().encode("utf-8-sig")


def workbook_bytes(rows, template=False):
    from openpyxl import Workbook
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    workbook.remove(workbook.active)
    sheets = ("Products",) if template else SHEETS
    for name in sheets:
        workbook.create_sheet(name)

    def write(sheet, values):
        sheet.append([literal(value) if isinstance(value, str) else value for value in values])

    if template:
        write(workbook.active, HEADERS)
        for data in rows:
            values = data.model_dump()
            write(workbook.active, [values[field] for field in HEADERS])
    else:
        summary, analysis, recommendations, losses, quality, assumptions = [workbook[name] for name in SHEETS]
        write(summary, ["Metric", "Value"])
        write(summary, ["Generated UTC", datetime.now(timezone.utc).replace(tzinfo=None)])
        summary["B2"].number_format = "yyyy-mm-dd hh:mm:ss"
        write(summary, ["Product count", len(rows)])
        write(summary, ["Quantity coverage", f"{sum(item.quantity_sold is not None for item in rows)}/{len(rows)}"])
        analysis_headers = ["SKU", "Product", "Marketplace", "Category", "Gross price", "Net revenue", "Contribution profit", "Contribution margin"]
        write(analysis, analysis_headers)
        write(recommendations, ["SKU", "Product", "Break-even price", "Suggested price", "Status", "Reason"])
        write(losses, analysis_headers)
        write(quality, ["SKU", "Issue"])
        write(assumptions, ["Assumption", "Value"])
        write(assumptions, ["Currency", "TRY"])
        write(assumptions, ["Model", "Contribution profit; prices include VAT and commission applies to gross price."])
        write(assumptions, ["Precision", "Excel numbers have approximately 15 significant decimal digits; source calculations use Decimal."])
        for data in rows:
            result = pricing_response(data)
            values = [data.sku, data.product_name, data.marketplace, data.category, data.selling_price_gross, Decimal(result["net_revenue"]), Decimal(result["contribution_profit"]), Decimal(result["contribution_margin"])]
            write(analysis, values)
            if result["profitability_status"] == "LOSS":
                write(losses, values)
            write(recommendations, [data.sku, data.product_name, Decimal(result["break_even_price_gross"]) if result["break_even_price_gross"] is not None else None, Decimal(result["suggested_price_gross"]) if result["suggested_price_gross"] is not None else None, result["recommendation_status"], result["recommendation_reason"]])
            if result["recommendation_status"] != "AVAILABLE":
                write(quality, [data.sku, result["recommendation_reason"]])
                recommendations.cell(recommendations.max_row, 5).fill = PatternFill("solid", fgColor="FFE6A7")
        for sheet in (analysis, losses):
            for row in sheet.iter_rows(min_row=2):
                for cell in row[4:7]:
                    cell.number_format = '#,##0.00 "TRY"'
                row[7].number_format = "0.00%"
            if sheet.max_row > 1:
                sheet.conditional_formatting.add(f"G2:G{sheet.max_row}", CellIsRule(operator="lessThan", formula=["0"], fill=PatternFill("solid", fgColor="FFC7CE")))
        for row in recommendations.iter_rows(min_row=2):
            for cell in row[2:4]:
                cell.number_format = '#,##0.00 "TRY"'
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor="102A43")
            cell.font = Font(color="FFFFFF", bold=True)
        for index, column in enumerate(sheet.columns, start=1):
            sheet.column_dimensions[get_column_letter(index)].width = min(50, max(14, max(len(str(cell.value or "")) for cell in column) + 2))
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def scenario_workbook_bytes(name, snapshot):
    from openpyxl import load_workbook
    from openpyxl.styles import Font, PatternFill

    result = snapshot["result"]
    rows = [ProductData.model_validate(item["scenario_input"]) for item in result["products"]]
    workbook = load_workbook(io.BytesIO(workbook_bytes(rows)))
    sheet = workbook.create_sheet("Scenario Comparison", 0)
    sheet.append(["Scenario", literal(name)])
    sheet.append(["Aggregation basis", literal(result["aggregation_basis"])])
    sheet.append(["Baseline contribution profit", Decimal(result["baseline_contribution_profit"])])
    sheet.append(["Scenario contribution profit", Decimal(result["scenario_contribution_profit"])])
    sheet.append(["Contribution profit difference", Decimal(result["contribution_profit_difference"])])
    sheet.append(["SKU", "Product", "Baseline unit profit", "Scenario unit profit", "Suggested gross price", "Status"])
    for item in result["products"]:
        suggestion = item["scenario"]["suggested_price_gross"]
        sheet.append([
            literal(item["input"]["sku"]), literal(item["input"]["product_name"]),
            Decimal(item["baseline"]["contribution_profit"]), Decimal(item["scenario"]["contribution_profit"]),
            Decimal(suggestion) if suggestion is not None else None, literal(item["scenario"]["recommendation_status"]),
        ])
    for cell in sheet[6]:
        cell.fill = PatternFill("solid", fgColor="102A43")
        cell.font = Font(color="FFFFFF", bold=True)
    sheet.freeze_panes = "A7"
    sheet.auto_filter.ref = f"A6:F{sheet.max_row}"
    for column in "ABCDEF":
        sheet.column_dimensions[column].width = 25
    for row in sheet.iter_rows(min_row=7, min_col=3, max_col=5):
        for cell in row:
            cell.number_format = '#,##0.00 "TRY"'
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def router_for(get_session):
    router = APIRouter(prefix="/api/v1", tags=["Reports"])

    def products(session, marketplace=None, category=None):
        query = select(Product, Marketplace).join(Marketplace)
        if marketplace:
            query = query.where(Marketplace.name == marketplace)
        if category:
            query = query.where(Product.category == category)
        return [to_data(*row) for row in session.execute(query.order_by(Product.id)).all()]

    def download(content, filename, media_type):
        return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    def xlsx(rows, template=False):
        try:
            return workbook_bytes(rows, template)
        except ImportError as exc:
            raise HTTPException(503, "Excel support requires the declared openpyxl dependency.") from exc

    @router.get("/reports/analysis.xlsx")
    def analysis(marketplace: str | None = None, category: str | None = None, session: Session = Depends(get_session)):
        return download(xlsx(products(session, marketplace, category)), "analysis.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    @router.get("/reports/scenarios/{scenario_id}.xlsx")
    def scenario_report(scenario_id: int, session: Session = Depends(get_session)):
        record = session.get(PricingScenario, scenario_id)
        if record is None:
            raise HTTPException(404, "Scenario not found.")
        snapshot = json.loads(record.snapshot)
        if any("scenario_input" not in item for item in snapshot["result"]["products"]):
            raise HTTPException(409, "This older scenario must be saved again before exporting.")
        try:
            content = scenario_workbook_bytes(record.name, snapshot)
        except ImportError as exc:
            raise HTTPException(503, "Excel support requires the declared openpyxl dependency.") from exc
        return download(content, f"scenario-{record.id}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    @router.get("/reports/products.csv")
    def export_csv(marketplace: str | None = None, category: str | None = None, session: Session = Depends(get_session)):
        return download(csv_content(products(session, marketplace, category)), "products.csv", "text/csv; charset=utf-8")

    @router.get("/templates/products.csv")
    def csv_template():
        return download(csv_content([]), "product-template.csv", "text/csv; charset=utf-8")

    @router.get("/templates/products.xlsx")
    def xlsx_template():
        return download(xlsx([], True), "product-template.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    return router
