"""Request details: change them any time and restart from the affected step."""
from __future__ import annotations

from fastapi import APIRouter

SCHEMA = ""


def router(db) -> APIRouter:
    return APIRouter()


def tick(db) -> None:
    return None
