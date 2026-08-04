"""The PDF reports must actually build.

report.py is the largest module in the project and the smoke suite never
exercised it: a failure in PDF generation used to leave CI green.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from binance_fifo_cl.engine import run  # noqa: E402

FIXTURES = Path(__file__).parent / 'fixtures'

pytest.importorskip('reportlab')

from binance_fifo_cl.report import (  # noqa: E402
    ascii_only, build_all, build_declaration, build_tax, build_traceability, clp,
)

REPORTS = ('informe_tributario.pdf', 'informe_trazabilidad.pdf', 'resumen_declaracion.pdf')


@pytest.fixture
def results(tmp_path):
    """A finished engine run, ready for the report builders."""
    run(FIXTURES, tmp_path, offline=True)
    return tmp_path


def test_build_all_writes_the_three_reports(results):
    paths = build_all(results, 'Ejemplo SpA', '77.123.456-7', '2025')
    assert len(paths) == 3
    for path in paths:
        assert Path(path).exists()
        assert Path(path).stat().st_size > 1000


def test_reports_are_valid_pdf_files(results):
    build_all(results, 'Ejemplo SpA', '77.123.456-7', '2025')
    for name in REPORTS:
        with open(results / name, 'rb') as fh:
            assert fh.read(5) == b'%PDF-', f'{name} is not a PDF'


def test_builders_work_without_taxpayer_details(results):
    """entity, rut and period are optional: the cover just omits them."""
    build_tax(results / 'results.csv', results / 'final_inventory.csv',
              results / 'solo_tributario.pdf')
    build_traceability(results)
    build_declaration(results)
    assert (results / 'solo_tributario.pdf').exists()
    for name in REPORTS[1:]:
        assert (results / name).exists()


def test_reports_can_be_rebuilt_without_recalculating(results):
    """The standalone CLI path: build twice over the same CSVs."""
    first = build_all(results, 'Ejemplo SpA')
    sizes = [Path(p).stat().st_size for p in first]
    second = build_all(results, 'Ejemplo SpA')
    assert [Path(p).stat().st_size for p in second] == sizes


def test_engine_no_report_leaves_only_the_csvs(tmp_path):
    run(FIXTURES, tmp_path, offline=True)
    assert not any((tmp_path / name).exists() for name in REPORTS)
    assert (tmp_path / 'results.csv').exists()
    assert (tmp_path / 'capital_flows.csv').exists()
    assert (tmp_path / 'final_inventory.csv').exists()


def test_clp_formats_with_thousands_separators():
    assert clp(1003778) == '1.003.778'
    assert clp(0) == '0'


def test_ascii_only_strips_accents_for_the_pdf_fonts():
    out = ascii_only('Enajenación de criptomonedas año 2025')
    assert out.isascii()
    assert 'Enajenaci' in out
