import csv

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .database import ROOT, Marketplace, Product
from .products import save_product
from .reports import workbook_bytes
from .schemas import ProductData
from fastapi.responses import Response


def sample_data():
    with (ROOT / "samples" / "sample_products.csv").open(encoding="utf-8", newline="") as source:
        rows = []
        for row in csv.DictReader(source):
            row["quantity_sold"] = int(row["quantity_sold"]) if row["quantity_sold"] else None
            rows.append(ProductData.model_validate(row))
        return rows


class SampleRequest(BaseModel):
    confirm_mix: bool = False


def router_for(get_session):
    router = APIRouter(prefix="/api/v1/samples", tags=["Samples"])

    @router.get("/products.xlsx")
    def sample_workbook():
        try:
            content = workbook_bytes(sample_data(), True)
        except ImportError as exc:
            raise HTTPException(503, "Excel support requires the declared openpyxl dependency.") from exc
        return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": 'attachment; filename="synthetic-products.xlsx"'})

    @router.post("/load")
    def load_samples(request: SampleRequest, session: Session = Depends(get_session)):
        count = session.scalar(select(func.count()).select_from(Product))
        if count and not request.confirm_mix:
            raise HTTPException(409, "Database is not empty. Explicitly confirm mixing synthetic samples with existing products.")
        inserted = skipped = 0
        for data in sample_data():
            market, sku = data.domain().identity
            existing = session.scalar(select(Product.id).join(Marketplace).where(Marketplace.name == market, Product.sku == sku))
            if existing:
                skipped += 1
            else:
                save_product(session, data)
                inserted += 1
        session.commit()
        return {"inserted": inserted, "skipped": skipped, "synthetic": True}

    return router
