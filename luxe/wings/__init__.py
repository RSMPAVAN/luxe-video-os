"""The wings of the studio. Every module here has the same three parts, so each can be built alone:

SCHEMA      tables of this wing (CREATE TABLE IF NOT EXISTS, triggers), run each time the database opens
router(db)  its addresses under /api
tick(db)    its own clock work, called about every 20 seconds while the app runs; it must return quickly

A wing that also makes films has WRITING, PRODUCTION, agent(), work() and finish(), like luxe/story.py.
"""
from __future__ import annotations

from importlib import import_module

NAMES = ("memory", "daily", "movies", "encounter", "brand", "characters", "approvals", "postpack", "rerelease", "requests", "ideas")


def modules() -> list:
    return [import_module(f"luxe.wings.{n}") for n in NAMES]
