"""Argument handling of the ingest command."""

from datetime import date

import pytest

from apod_search.entrypoints import cli


def test_days_default_to_30() -> None:
    assert cli.parse_args([]).days == 30


def test_explicit_range() -> None:
    ns = cli.parse_args(["--start", "2025-01-01", "--end", "2025-01-31"])
    assert cli.resolve_range(ns) == (date(2025, 1, 1), date(2025, 1, 31))


@pytest.mark.parametrize(
    "argv",
    [
        ["--days", "5", "--start", "2025-01-01", "--end", "2025-01-02"],
        ["--start", "2025-01-01"],
        ["--days", "0"],
        ["--start", "2025-01-02", "--end", "2025-01-01"],
        ["--reembed", "--days", "5"],
    ],
)
def test_rejects_invalid_arguments(argv: list[str]) -> None:
    with pytest.raises(SystemExit):
        cli.parse_args(argv)


def test_reembed_takes_no_dates() -> None:
    ns = cli.parse_args(["--reembed"])
    assert ns.reembed
    assert ns.days is None
