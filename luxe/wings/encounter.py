"""The Encounter: guests, topics, script and guest permission."""
from __future__ import annotations

from fastapi import APIRouter

from luxe.story import FACT_CHECK, PRODUCTION, REWRITING, WRITING, agent, finish, work  # noqa: F401

SCHEMA = ""


def router(db) -> APIRouter:
    return APIRouter()


def tick(db) -> None:
    return None
