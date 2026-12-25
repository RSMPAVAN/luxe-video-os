"""Everything that waits for the owner, in one list."""
from __future__ import annotations

from fastapi import APIRouter

SCHEMA = ""


def router(db) -> APIRouter:
    return APIRouter()


def tick(db) -> None:
    return None
