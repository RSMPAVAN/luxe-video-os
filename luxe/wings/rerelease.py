"""Every video goes out again after 10 days, except news."""
from __future__ import annotations

from fastapi import APIRouter

SCHEMA = ""


def router(db) -> APIRouter:
    return APIRouter()


def tick(db) -> None:
    return None
