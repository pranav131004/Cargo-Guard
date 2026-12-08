from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class InvoiceItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_id: Optional[str] = Field(default=None, description="SKU, product code, item code or product ID exactly as printed.")
    item_name: Optional[str] = Field(default=None, description="Main product or service name exactly as printed.")
    description: Optional[str] = Field(default=None, description="Full additional product description, model, size or specification.")
    country_of_origin: Optional[str] = Field(default=None, description="Country of origin when explicitly shown.")
    quantity: Optional[float] = None
    unit: Optional[str] = None
    displayed_price: Optional[float] = Field(default=None, description="Price value as displayed in the row.")
    price_basis: Optional[str] = Field(default=None, description="unit_price, line_amount, or unknown.")
    unit_price: Optional[float] = None
    tax: Optional[float] = None
    amount: Optional[float] = Field(default=None, description="Extended line amount.")
    confidence: Optional[float] = Field(default=None, ge=0, le=1, description="Model-estimated confidence, not calibrated probability.")


class InvoiceData(BaseModel):
    model_config = ConfigDict(extra="ignore")

    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    vendor_name: Optional[str] = None
    vendor_address: Optional[str] = None
    bill_to: Optional[str] = None
    bill_to_address: Optional[str] = None
    ship_to: Optional[str] = None
    ship_to_address: Optional[str] = None
    currency: Optional[str] = None
    items: List[InvoiceItem] = Field(default_factory=list)
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    discount_amount: Optional[float] = None
    fees: Optional[float] = None
    shipping_amount: Optional[float] = None
    total: Optional[float] = None
    notes: Optional[str] = None
    extraction_warnings: List[str] = Field(default_factory=list)
