"""Dolar Observado: lookup bounds, page parsing and the embedded cross-check.

No test here touches the network. Two kinds of HTML are used:

- `fixtures/sii-dolar2025.html`, the real table saved from the SII page. This is
  what proves the parser reads the actual site.
- Pages built locally from the embedded table, for the variants the fixture
  cannot show: the transposed layout and the malformed cases.
"""
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from binance_fifo_cl import dolar_sii  # noqa: E402
from binance_fifo_cl.dolar_sii import (  # noqa: E402
    D2025, DolarParseError, DolarUnavailable, check_against_embedded, dolar,
    parse_year_html,
)

MONTH_NAMES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
               'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

REAL_PAGE = Path(__file__).parent / 'fixtures' / 'sii-dolar2025.html'
EMBEDDED_2025_DAYS = sum(len(v) for v in D2025.values())


def _cl(value):
    """996.46 -> '996,46'; 1011.82 -> '1.011,82'."""
    whole, frac = f'{value:.2f}'.split('.')
    if len(whole) > 3:
        whole = f'{whole[:-3]}.{whole[-3:]}'
    return f'{whole},{frac}'


def months_as_columns(table, title='Dolar Observado'):
    """Days down the rows, months across the columns."""
    head = ''.join(f'<th>{n}</th>' for n in MONTH_NAMES)
    body = []
    for day in range(1, 32):
        cells = ''.join(
            f'<td>{_cl(table[m][day]) if day in table.get(m, {}) else ""}</td>'
            for m in range(1, 13))
        body.append(f'<tr><td>{day}</td>{cells}</tr>')
    return (f'<html><body><h1>{title}</h1><table>'
            f'<tr><th>Dia</th>{head}</tr>{"".join(body)}</table></body></html>')


def months_as_rows(table):
    """The transposed layout: months down the rows, days across the columns."""
    head = ''.join(f'<th>{d}</th>' for d in range(1, 32))
    body = []
    for m in range(1, 13):
        cells = ''.join(
            f'<td>{_cl(table[m][d]) if d in table.get(m, {}) else ""}</td>'
            for d in range(1, 32))
        body.append(f'<tr><td>{MONTH_NAMES[m - 1]}</td>{cells}</tr>')
    return (f'<html><body><table><tr><th>Mes</th>{head}</tr>'
            f'{"".join(body)}</table></body></html>')


# ------------------------------------------------------------------ lookup --

def test_published_value_is_returned_exactly():
    assert dolar(dt.datetime(2025, 12, 30)) == pytest.approx(911.18)


def test_unpublished_day_takes_the_last_published_value():
    # 31 Dec 2025 is a holiday: the value of the 30th applies
    assert dolar(dt.datetime(2025, 12, 31)) == pytest.approx(911.18)


def test_accepts_a_plain_date():
    assert dolar(dt.date(2025, 12, 30)) == pytest.approx(911.18)


def test_year_with_no_table_raises_instead_of_guessing():
    """The bug this replaces: 2024 silently returned the rate of 2 Jan 2025."""
    with pytest.raises(DolarUnavailable) as exc:
        dolar(dt.datetime(2024, 6, 15), max_stale_days=10)
    assert '2024' in str(exc.value)


def test_date_far_past_the_last_published_value_raises():
    """Coverage ends 3 Jul 2026; a date months later must not reuse it."""
    with pytest.raises(DolarUnavailable) as exc:
        dolar(dt.datetime(2026, 12, 20))
    assert '2026-07-03' in str(exc.value)


def test_gap_within_tolerance_still_fills_forward():
    # 4 Jul 2026 is the day after the last published value
    assert dolar(dt.datetime(2026, 7, 4)) == pytest.approx(921.70)


def test_january_first_falls_back_across_the_year_boundary():
    # 1 Jan 2026 is a holiday: the last value of 2025 applies
    assert dolar(dt.datetime(2026, 1, 1)) == pytest.approx(911.18)


# -------------------------------------------------- parsing the real page --

@pytest.fixture(scope='module')
def real_page():
    return REAL_PAGE.read_text(encoding='utf-8')


def test_real_sii_page_parses(real_page):
    """The layout the SII actually serves: <th> day cells, Ene..Dic headers."""
    parsed = parse_year_html(real_page, 2025)
    assert sum(len(v) for v in parsed.values()) == EMBEDDED_2025_DAYS


def test_real_sii_page_matches_the_embedded_table_exactly(real_page):
    """Every published value of 2025, read from the site, byte for byte."""
    parsed = parse_year_html(real_page, 2025)
    shared, mismatches = check_against_embedded(2025, parsed)
    assert shared == EMBEDDED_2025_DAYS
    assert mismatches == []


def test_real_page_thousands_separator(real_page):
    """6 Jan 2025 is served as '1.011,82'."""
    parsed = parse_year_html(real_page, 2025)
    assert parsed[1][6] == pytest.approx(1011.82)


def test_real_page_leaves_unpublished_days_out(real_page):
    """Non-publication days are &nbsp; cells and must not become values."""
    parsed = parse_year_html(real_page, 2025)
    assert 1 not in parsed[1]        # 1 Jan, holiday
    assert 8 not in parsed[12]       # 8 Dec, holiday
    assert 31 not in parsed[12]      # 31 Dec, no publication


def test_real_page_survives_the_full_validation(real_page, monkeypatch):
    """fetch_year on the real page: parse plus every validation gate."""
    monkeypatch.setattr(dolar_sii, 'download', lambda year, timeout=None: real_page)
    table = dolar_sii.fetch_year(2025, today=dt.date(2026, 8, 4))
    assert sum(len(v) for v in table.values()) == EMBEDDED_2025_DAYS


# -------------------------------------------------------- parsing variants --

def test_parses_months_as_columns():
    parsed = parse_year_html(months_as_columns(D2025), 2025)
    assert parsed[1][2] == pytest.approx(996.46)
    assert parsed[12][30] == pytest.approx(911.18)
    assert sum(len(v) for v in parsed.values()) == sum(len(v) for v in D2025.values())


def test_parses_months_as_rows():
    parsed = parse_year_html(months_as_rows(D2025), 2025)
    assert parsed[1][2] == pytest.approx(996.46)
    assert parsed[12][30] == pytest.approx(911.18)


def test_thousands_separator_is_read_correctly():
    """1.011,82 must be 1011.82, not 1.01182 and not 101182."""
    parsed = parse_year_html(months_as_columns(D2025), 2025)
    assert parsed[1][6] == pytest.approx(1011.82)


def test_impossible_dates_in_the_grid_are_dropped():
    """The grid has 31 rows; February must not gain a 30th."""
    parsed = parse_year_html(months_as_columns(D2025), 2025)
    assert 30 not in parsed.get(2, {})


def test_page_without_a_month_table_is_rejected():
    with pytest.raises(DolarParseError):
        parse_year_html('<html><body><p>Servicio no disponible</p></body></html>', 2025)


def test_page_with_headers_but_no_values_is_rejected():
    head = ''.join(f'<th>{n}</th>' for n in MONTH_NAMES)
    with pytest.raises(DolarParseError):
        parse_year_html(f'<table><tr><th>Dia</th>{head}</tr></table>', 2025)


# ------------------------------------------------------------ cross-check --

def test_a_faithful_parse_matches_the_embedded_table():
    parsed = parse_year_html(months_as_columns(D2025), 2025)
    shared, mismatches = check_against_embedded(2025, parsed)
    assert shared == sum(len(v) for v in D2025.values())
    assert mismatches == []


def test_a_shifted_parse_is_caught_by_the_cross_check():
    """If the parser misread a column, the embedded table must expose it."""
    parsed = parse_year_html(months_as_columns(D2025), 2025)
    parsed[3][3] = parsed[3][3] + 5.0
    shared, mismatches = check_against_embedded(2025, parsed)
    assert len(mismatches) == 1
    assert mismatches[0][0] == dt.date(2025, 3, 3)


def test_fetching_a_misparsed_year_fails_loudly(monkeypatch):
    """A layout change must abort the fetch, never reach the conversion."""
    broken = months_as_columns({m: {d: 500.0 for d in days}
                                for m, days in D2025.items()})
    monkeypatch.setattr(dolar_sii, 'download', lambda year, timeout=None: broken)
    with pytest.raises(DolarParseError) as exc:
        dolar_sii.fetch_year(2025, today=dt.date(2026, 8, 4))
    assert 'no coinciden' in str(exc.value)


def test_a_year_short_of_business_days_is_rejected(monkeypatch):
    """A truncated page for a closed year must not pass as complete."""
    partial = months_as_columns({1: D2025[1]})
    monkeypatch.setattr(dolar_sii, 'download', lambda year, timeout=None: partial)
    with pytest.raises(DolarParseError) as exc:
        dolar_sii.fetch_year(2025, today=dt.date(2026, 8, 4))
    assert 'anio cerrado' in str(exc.value)


# --------------------------------------------------------- year resolution --

def test_load_year_falls_back_to_embedded_when_the_sii_is_unreachable(monkeypatch, tmp_path):
    monkeypatch.setenv('CRYPTO_DECLARACION_SII_CACHE', str(tmp_path))

    def boom(year, timeout=None):
        raise OSError('network unreachable')

    monkeypatch.setattr(dolar_sii, 'download', boom)
    table, origin = dolar_sii.load_year(2025, today=dt.date(2026, 8, 4))
    assert origin == 'embedded'
    assert table[12][30] == pytest.approx(911.18)


def test_load_year_reports_nothing_for_an_unknown_unreachable_year(monkeypatch, tmp_path):
    monkeypatch.setenv('CRYPTO_DECLARACION_SII_CACHE', str(tmp_path))

    def boom(year, timeout=None):
        raise OSError('network unreachable')

    monkeypatch.setattr(dolar_sii, 'download', boom)
    table, origin = dolar_sii.load_year(2019, today=dt.date(2026, 8, 4))
    assert table is None and origin is None


def test_a_fetched_year_is_cached_and_reused(monkeypatch, tmp_path):
    monkeypatch.setenv('CRYPTO_DECLARACION_SII_CACHE', str(tmp_path))
    page = months_as_columns(D2025)
    calls = []

    def counted(year, timeout=None):
        calls.append(year)
        return page

    monkeypatch.setattr(dolar_sii, 'download', counted)
    _, first = dolar_sii.load_year(2025, today=dt.date(2026, 8, 4))
    _, second = dolar_sii.load_year(2025, today=dt.date(2026, 8, 4))
    assert first == 'sii' and second == 'cache'
    assert calls == [2025]           # the second call never hit the network
    assert (tmp_path / 'dolar2025.json').exists()


def test_offline_never_downloads(monkeypatch, tmp_path):
    monkeypatch.setenv('CRYPTO_DECLARACION_SII_CACHE', str(tmp_path))

    def boom(year, timeout=None):
        raise AssertionError('offline must not reach the network')

    monkeypatch.setattr(dolar_sii, 'download', boom)
    table, origin = dolar_sii.load_year(2025, offline=True, today=dt.date(2026, 8, 4))
    assert origin == 'embedded' and table is not None


def test_ensure_years_reports_the_origin_of_each_year(monkeypatch, tmp_path):
    monkeypatch.setenv('CRYPTO_DECLARACION_SII_CACHE', str(tmp_path))
    report = dolar_sii.ensure_years([2025, 2026], offline=True, today=dt.date(2026, 8, 4))
    assert report == {2025: 'embedded', 2026: 'embedded'}
