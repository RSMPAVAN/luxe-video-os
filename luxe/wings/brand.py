"""Brand studio: request, story builder and the brand's own yes."""
from __future__ import annotations

from fastapi import APIRouter

from luxe.story import FACT_CHECK, PRODUCTION, REWRITING, WRITING, agent, finish, work  # noqa: F401

SCHEMA = ""


def router(db) -> APIRouter:
    return APIRouter()


def tick(db) -> None:
    return None
