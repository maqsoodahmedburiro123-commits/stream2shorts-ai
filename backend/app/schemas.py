"""Pydantic request/response schemas."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

CropMode = Literal["smart", "center", "subject", "blur", "gamezoom", "split", "pip"]
BrollMode = Literal["none", "source", "upload", "pexels", "pip", "split"]
CaptionStyle = Literal["karaoke", "clean"]
Pacing = Literal["fast", "normal", "story"]


class ProjectSettings(BaseModel):
    chunk_minutes: int = Field(default=15, description="Chunk size in minutes: 5/10/15/30/60")
    preferred_clip_count: int = Field(
        default=6, ge=0, le=30,
        description="Soft cap on candidates. Quality is never padded - fewer great "
                    "clips beat many weak ones.",
    )
    min_clip_seconds: int = Field(default=20, ge=8, le=90)
    max_clip_seconds: int = Field(default=45, ge=15, le=90)
    pacing: Pacing = "normal"                # fast 20-35s | normal 30-45s | story 40-60s
    language: str = "auto"                   # source language or 'auto'
    caption_language: Literal["en", "hi", "hinglish"] = "en"
    caption_style: CaptionStyle = "karaoke"
    resolution: Literal["1080x1920", "720x1280"] = "1080x1920"
    crop_mode: CropMode = "smart"
    broll_mode: BrollMode = "none"
    sfx: bool = True                         # whoosh/impact sound design
    music: bool = False                      # requires user files in data/music
    denoise: bool = False
    normalize_audio: bool = True


class CreateProjectRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    game: Optional[str] = Field(default=None, max_length=80)
    settings: ProjectSettings = ProjectSettings()


class YouTubeRequest(BaseModel):
    url: str = Field(min_length=8, max_length=300)


class RenderRequest(BaseModel):
    candidate_ids: list[str] = Field(min_length=1, max_length=30)
    crop_mode: Optional[CropMode] = None
    caption_style: Optional[CaptionStyle] = None
    broll_mode: Optional[BrollMode] = None
    sfx: Optional[bool] = None
    music: Optional[bool] = None


class KeysRequest(BaseModel):
    gemini_api_key: Optional[str] = None
    pexels_api_key: Optional[str] = None


class SettingsUpdate(BaseModel):
    chunk_minutes: Optional[int] = Field(default=None)
    whisper_model: Optional[str] = Field(default=None, max_length=32)
    resolution: Optional[str] = None
    caption_style: Optional[CaptionStyle] = None
    broll_mode: Optional[BrollMode] = None
    max_upload_mb: Optional[int] = Field(default=None, ge=64, le=65536)
    max_duration_h: Optional[float] = Field(default=None, ge=0.5, le=72.0)


class StorageUpdateRequest(BaseModel):
    """Change where the app stores videos/chunks/exports. Takes effect after restart."""
    path: str = Field(min_length=2, max_length=300)
    move_data: bool = False


class QCRequest(BaseModel):
    decision: Literal["approve", "veto"]
