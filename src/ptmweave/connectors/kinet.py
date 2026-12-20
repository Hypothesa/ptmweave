"""KiNet: kinase-substrate interactions (kind "edges"). **Off**: no data licence or terms of use were found, and there
is no documented download URL or API (see the ``reason`` in sources.toml, read 2026-12-20).

The portal (https://kinet.kinametrix.com/, an R Shiny app) offers the full table only as a button; ptmweave does not
scrape. No parser is written: the table's format is not documented (column names were seen only in commented-out code
of https://github.com/GauravPandeyLab/KiNet), and ptmweave does not invent formats.
"""
from __future__ import annotations

from . import require_enabled, source_meta

NAME = "kinet"
HOMEPAGE = "https://kinet.kinametrix.com/"


def meta(cache=None, **options) -> dict:
    return source_meta(NAME, cache)


def fetch(cache, **options) -> list[dict]:
    require_enabled(NAME)
    raise NotImplementedError("kinet: no documented download URL")


def read(cache, resolver, sites=None, proteins=None, **options):
    require_enabled(NAME)
    raise NotImplementedError("kinet: no documented download URL, so no documented file format")
