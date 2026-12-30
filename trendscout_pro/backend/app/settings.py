import json
from decimal import Decimal, InvalidOperation
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from trendscout_pro.domain.validation import MAX_MONEY, _effective_places
from .database import AppSettings


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["en", "tr"] = "tr"
    currency: Literal["TRY"] = "TRY"
    default_vat_rate: str = "0.20"
    default_target_margin: str = "0.30"
    default_shipping_cost: str = "0.00"
    default_commission_rate: str = "0.00"
    default_packaging_cost: str = "0.00"
    number_format: Literal["en", "tr"] = "tr"
    page_size: int = Field(default=25, ge=1, le=100, strict=True)

    @field_validator("default_vat_rate", "default_target_margin", "default_shipping_cost", "default_commission_rate", "default_packaging_cost")
    @classmethod
    def valid_decimal(cls, value, info):
        try:
            number = Decimal(value)
            if not number.is_finite() or number < 0:
                raise ValueError
            if info.field_name in ("default_shipping_cost", "default_packaging_cost"):
                valid = number <= MAX_MONEY and _effective_places(number) <= 2
            else:
                valid = (number <= 1 if info.field_name == "default_vat_rate" else number < 1) and _effective_places(number) <= 6
            if not valid:
                raise ValueError
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("Use a finite Decimal value within domain limits.") from exc
        return value


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["en", "tr"] | None = None
    currency: Literal["TRY"] | None = None
    default_vat_rate: str | None = None
    default_target_margin: str | None = None
    default_shipping_cost: str | None = None
    default_commission_rate: str | None = None
    default_packaging_cost: str | None = None
    number_format: Literal["en", "tr"] | None = None
    page_size: int | None = Field(default=None, ge=1, le=100, strict=True)


def router_for(get_session):
    router = APIRouter(prefix="/api/v1/settings", tags=["Settings"])

    @router.get("")
    def get_settings(session: Session = Depends(get_session)):
        record = session.get(AppSettings, 1)
        return Settings.model_validate_json(record.payload) if record else Settings()

    @router.patch("")
    def update_settings(patch: SettingsPatch, session: Session = Depends(get_session)):
        record = session.get(AppSettings, 1)
        existing = Settings.model_validate_json(record.payload) if record else Settings()
        values = existing.model_dump()
        values.update(patch.model_dump(exclude_unset=True))
        updated = Settings.model_validate(values)
        if record is None:
            record = AppSettings(id=1, payload=updated.model_dump_json())
            session.add(record)
        else:
            record.payload = updated.model_dump_json()
        session.commit()
        return updated

    return router
