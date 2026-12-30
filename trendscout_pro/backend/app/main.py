from collections import Counter
import os
from decimal import Decimal, InvalidOperation

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from trendscout_pro.domain.errors import DomainValidationError
from .database import Base, Marketplace, Product, ROOT, make_engine, session_factory
from .products import find_product, pricing_response, product_response, save_product, to_data
from .schemas import BatchRequest, PricingRequest, ProductData, ProductPatch


def create_app(engine=None, demo=False):
    if demo:
        if engine is not None:
            raise ValueError("Demo mode always creates its own in-memory database.")
        import csv
        engine = make_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        with session_factory(engine)() as session:
            with (ROOT / "samples" / "portfolio_products.csv").open(encoding="utf-8-sig", newline="") as source:
                for row in csv.DictReader(source):
                    row["quantity_sold"] = int(row["quantity_sold"]) if row["quantity_sold"] else None
                    save_product(session, ProductData.model_validate(row))
            session.commit()
    app = FastAPI(title="TrendScout Pro API", version="0.3.0", docs_url=None if demo else "/docs", redoc_url=None if demo else "/redoc", openapi_url=None if demo else "/openapi.json")
    hosts = ["127.0.0.1", "localhost", "testserver"] + (["*.onrender.com"] if demo else [])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
    app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5174", "http://localhost:5174"], allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type"])
    app.state.engine = engine
    app.state.demo = demo
    if demo:
        from .demo import DemoSafetyMiddleware
        app.add_middleware(DemoSafetyMiddleware)

        @app.exception_handler(Exception)
        async def demo_unexpected_error(_request: Request, _exc: Exception):
            return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_ERROR", "message": "Request could not be completed.", "details": []}})

    @app.get("/api/v1/meta")
    def metadata():
        return {"demo": demo, "read_only": demo}

    def get_session():
        if app.state.engine is None:
            app.state.engine = make_engine()
        session = session_factory(app.state.engine)()
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    @app.exception_handler(DomainValidationError)
    async def domain_error(_request: Request, exc: DomainValidationError):
        return JSONResponse(status_code=422, content={"error": {"code": "INVALID_PRODUCT", "message": "Product validation failed.", "details": [] if demo else [vars(issue) for issue in exc.issues]}})

    @app.exception_handler(RequestValidationError)
    async def request_error(_request: Request, exc: RequestValidationError):
        details = [{"field": ".".join(map(str, issue["loc"])), "code": issue["type"], "message": issue["msg"]} for issue in exc.errors()]
        return JSONResponse(status_code=422, content={"error": {"code": "INVALID_REQUEST", "message": "Request validation failed.", "details": [] if demo else details}})

    @app.exception_handler(ValidationError)
    async def model_error(_request: Request, exc: ValidationError):
        details = [{"field": ".".join(map(str, issue["loc"])), "code": issue["type"], "message": issue["msg"]} for issue in exc.errors()]
        return JSONResponse(status_code=422, content={"error": {"code": "INVALID_REQUEST", "message": "Request validation failed.", "details": [] if demo else details}})

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"error": {"code": "NOT_FOUND" if exc.status_code == 404 else "REQUEST_ERROR", "message": "Request could not be completed." if demo else str(exc.detail), "details": []}})

    @app.exception_handler(IntegrityError)
    async def integrity_error(_request: Request, _exc: IntegrityError):
        return JSONResponse(status_code=409, content={"error": {"code": "CONFLICT", "message": "The product identity already exists or violates a database constraint.", "details": []}})

    @app.exception_handler(InvalidOperation)
    @app.exception_handler(ValueError)
    async def value_error(_request: Request, _exc: Exception):
        return JSONResponse(status_code=422, content={"error": {"code": "INVALID_VALUE", "message": "A supplied value is invalid.", "details": []}})

    @app.get("/health", tags=["Health"])
    def health(session: Session = Depends(get_session)):
        try:
            session.execute(text("SELECT 1"))
            required = {"products", "marketplaces", "import_batches", "pricing_scenarios", "app_settings"}
            if not required.issubset(inspect(session.bind).get_table_names()):
                raise RuntimeError("Required schema is missing")
            if not demo and ("alembic_version" not in inspect(session.bind).get_table_names() or not session.execute(text("SELECT version_num FROM alembic_version")).first()):
                raise RuntimeError("Migration version is missing")
        except (SQLAlchemyError, RuntimeError):
            return JSONResponse(status_code=503, content={"error": {"code": "DATABASE_UNAVAILABLE", "message": "Database or required schema is unavailable.", "details": []}})
        return {"status": "ok", "database": "ok"}

    @app.post("/api/v1/products", status_code=201, tags=["Products"])
    def create_product(data: ProductData, session: Session = Depends(get_session)):
        product, marketplace = save_product(session, data)
        session.commit()
        return product_response(product, marketplace)

    @app.get("/api/v1/products", tags=["Products"])
    def list_products(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), search: str | None = None, marketplace: str | None = None, category: str | None = None, profitability_status: str | None = Query(None, pattern="^(PROFIT|LOSS|BREAK_EVEN)$"), sort: str = Query("id", pattern="^(id|sku|product_name|marketplace|category)$"), descending: bool = False, session: Session = Depends(get_session)):
        query = select(Product, Marketplace).join(Marketplace)
        if search:
            escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            query = query.where(Product.sku.ilike(f"%{escaped}%", escape="\\") | Product.product_name.ilike(f"%{escaped}%", escape="\\"))
        if marketplace:
            query = query.where(Marketplace.name == marketplace.strip())
        if category:
            query = query.where(Product.category == category)
        column = Marketplace.name if sort == "marketplace" else getattr(Product, sort)
        query = query.order_by(column.desc() if descending else column.asc(), Product.id)
        rows = session.execute(query).all()
        if profitability_status:
            rows = [row for row in rows if pricing_response(to_data(*row))["profitability_status"] == profitability_status]
        total = len(rows)
        rows = rows[(page - 1) * page_size:page * page_size]
        return {"items": [product_response(*row) for row in rows], "total": total, "page": page, "page_size": page_size}

    @app.get("/api/v1/products/{product_id}", tags=["Products"])
    def get_product(product_id: int, session: Session = Depends(get_session)):
        return product_response(*find_product(session, product_id))

    @app.patch("/api/v1/products/{product_id}", tags=["Products"])
    def update_product(product_id: int, patch: ProductPatch, session: Session = Depends(get_session)):
        product, marketplace = find_product(session, product_id)
        values = to_data(product, marketplace).model_dump()
        values.update(patch.model_dump(exclude_unset=True))
        data = ProductData.model_validate(values)
        product, marketplace = save_product(session, data, product)
        session.commit()
        return product_response(product, marketplace)

    @app.delete("/api/v1/products/{product_id}", status_code=204, tags=["Products"])
    def delete_product(product_id: int, session: Session = Depends(get_session)):
        product, _marketplace = find_product(session, product_id)
        session.delete(product)
        session.commit()

    @app.post("/api/v1/pricing/calculate", tags=["Pricing"])
    def calculate(request: PricingRequest):
        return pricing_response(request.product, request.target_margin)

    @app.get("/api/v1/pricing/products/{product_id}", tags=["Pricing"])
    def product_pricing(product_id: int, session: Session = Depends(get_session)):
        return pricing_response(to_data(*find_product(session, product_id)))

    @app.post("/api/v1/pricing/batch", tags=["Pricing"])
    def batch_pricing(request: BatchRequest, session: Session = Depends(get_session)):
        return {"items": [{"product_id": product_id, "pricing": pricing_response(to_data(*find_product(session, product_id)), request.target_margin)} for product_id in request.product_ids]}

    @app.get("/api/v1/dashboard", tags=["Dashboard"])
    def dashboard(session: Session = Depends(get_session)):
        from .dashboard import summarize
        rows = session.execute(select(Product, Marketplace).join(Marketplace)).all()
        return summarize(rows, session)

    from .imports import router_for
    app.include_router(router_for(get_session))
    from .scenarios import router_for as scenarios_router
    app.include_router(scenarios_router(get_session))
    from .reports import router_for as reports_router
    app.include_router(reports_router(get_session))
    from .samples import router_for as samples_router
    app.include_router(samples_router(get_session))
    from .settings import router_for as settings_router
    app.include_router(settings_router(get_session))
    if demo:
        from fastapi.responses import FileResponse
        from fastapi.staticfiles import StaticFiles
        dist = ROOT / "frontend" / "dist"
        if (dist / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str):
            if path.startswith("api/") or not (dist / "index.html").is_file():
                raise HTTPException(404, "Not found")
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})
    return app


app = create_app(demo=os.environ.get("TRENDSCOUT_DEMO") == "1")
