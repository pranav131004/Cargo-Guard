"""Pydantic schemas for the CargoGuard SSIM comparison API endpoint."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class ImageDimensions(BaseModel):
    width: int
    height: int


class OriginalDimensions(BaseModel):
    image1: ImageDimensions
    image2: ImageDimensions


class DifferenceRegionOut(BaseModel):
    x: int
    y: int
    width: int
    height: int
    area: float
    mean_diff: float
    max_diff: int


class SSIMComparisonResponse(BaseModel):
    ssim_score: float = Field(..., description="Global SSIM score in [-1, 1].")
    similarity_percentage: float = Field(..., description="Similarity scaled to 0-100%.")
    min_local_ssim: float = Field(..., description="Minimum local SSIM across all patches.")
    largest_region_area_ratio: float = Field(
        ..., description="Area of the largest changed region divided by total image pixels."
    )
    difference_map_path: str = Field(..., description="Saved SSIM difference heatmap path.")
    highlighted_image_path: str = Field(..., description="Saved Image B with bounding boxes.")
    comparison_panel_path: str = Field(..., description="Saved 4-panel visual summary.")
    comparison_status: str = Field(..., description="'success' or 'failed'.")
    error_message: Optional[str] = None
    was_resized: bool
    original_dimensions: OriginalDimensions
    compared_dimensions: ImageDimensions
    changed_region_count: int
    difference_regions: List[DifferenceRegionOut]
    inspection_note: str = (
        "SSIM provides supporting evidence of structural differences and does not "
        "independently classify cargo as prohibited or confirm tampering."
    )
