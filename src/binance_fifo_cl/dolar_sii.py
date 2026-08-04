"""SII Dolar Observado.

Values are taken from the SII site, one page per year:

    https://www.sii.cl/valores_y_fechas/dolar/dolar<YEAR>.htm

The page is fetched, parsed, cross-checked against the embedded table and cached
on disk. The embedded table (2025 and part of 2026) is the offline fallback and
doubles as ground truth: whenever a fetched year overlaps it, every shared date
must agree or the parse is rejected. That way a change in the page layout makes
the fetch fail loudly instead of yielding wrong figures.

Days without a published value (weekends, holidays) resolve to the last
published value. That fill is bounded: a gap wider than MAX_STALE_DAYS means the
table does not really cover the date, and DolarUnavailable is raised rather than
returning a stale figure.
"""
import datetime as dt
import html
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

SII_URL = 'https://www.sii.cl/valores_y_fechas/dolar/dolar{year}.htm'

# A published value carries at most this many calendar days forward. Weekends
# and holiday runs fit; a stale or truncated table does not.
MAX_STALE_DAYS = 10

# Plausibility band for the observed dollar in CLP. Wide on purpose: it only has
# to reject parse debris (years, day numbers, percentages), not judge the rate.
MIN_PLAUSIBLE, MAX_PLAUSIBLE = 200.0, 5000.0

# A complete past year has around 250 business days.
MIN_DAYS_COMPLETE_YEAR = 200

CACHE_TTL_HOURS = 24  # only applies to the current year; past years never expire

FETCH_TIMEOUT = 20
_USER_AGENT = 'crypto-declaracion-sii (+https://github.com/cavilesq/crypto-declaracion-sii)'


class DolarUnavailable(Exception):
    """No published value covers the requested date."""


class DolarParseError(Exception):
    """The SII page could not be parsed into a usable table."""


D2025 = {
 1: {2:996.46,3:999.84,6:1011.82,7:1010.98,8:1005.85,9:1007.51,10:1003.92,13:1009.20,14:1012.76,15:1004.67,16:1001.93,17:1010.68,20:1012.36,21:1001.93,22:1002.14,23:995.22,24:989.83,27:982.95,28:985.64,29:992.07,30:990.94,31:988.10},
 2: {3:984.22,4:987.12,5:977.58,6:969.47,7:967.59,10:960.60,11:960.81,12:961.89,13:956.63,14:949.52,17:939.54,18:947.13,19:950.43,20:951.78,21:944.65,24:942.52,25:946.96,26:940.99,27:941.76,28:951.21},
 3: {3:954.22,4:953.11,5:948.87,6:936.70,7:926.52,10:928.25,11:931.13,12:937.45,13:932.28,14:940.20,17:932.36,18:923.32,19:917.97,20:917.76,21:926.15,24:932.14,25:926.41,26:919.92,27:920.98,28:931.75,31:946.10},
 4: {1:953.07,2:946.28,3:949.83,4:946.59,7:975.82,8:990.68,9:993.89,10:1000.01,11:988.97,14:978.09,15:966.07,16:967.15,17:969.23,21:968.71,22:961.14,23:950.04,24:938.02,25:937.81,28:936.74,29:937.54,30:945.42},
 5: {2:955.67,5:940.95,6:940.18,7:939.67,8:945.44,9:941.22,12:933.26,13:941.20,14:940.18,15:939.43,16:940.25,19:944.46,20:936.69,22:942.21,23:944.84,26:940.81,27:938.28,28:937.93,29:940.21,30:937.37},
 6: {2:941.97,3:939.65,4:941.53,5:936.89,6:930.79,9:933.91,10:937.09,11:938.88,12:936.36,13:930.25,16:937.78,17:935.21,18:939.29,19:943.36,23:947.03,24:950.16,25:937.89,26:936.29,27:930.67,30:935.74},
 7: {1:933.42,2:926.62,3:926.51,4:927.87,7:932.34,8:940.28,9:945.39,10:948.33,11:950.43,14:955.73,15:967.22,17:965.65,18:966.78,21:961.55,22:956.65,23:953.40,24:948.93,25:951.27,28:957.82,29:969.75,30:970.09,31:978.07},
 8: {1:976.80,4:967.48,5:964.28,6:966.02,7:976.42,8:971.88,11:965.64,12:969.77,13:962.28,14:952.37,18:961.84,19:966.24,20:963.57,21:965.06,22:968.63,25:964.15,26:962.51,27:965.01,28:968.64,29:967.48},
 9: {1:965.28,2:968.35,3:974.13,4:969.46,5:971.22,8:964.58,9:967.07,10:966.35,11:962.73,12:955.47,15:954.58,16:951.14,17:948.57,22:951.03,23:954.72,24:952.87,25:953.24,26:956.42,29:958.90,30:961.24},
 10:{1:962.39,2:959.19,3:961.54,6:963.17,7:963.09,8:961.61,9:951.45,10:948.77,13:954.37,14:957.66,15:963.69,16:959.36,17:956.13,20:960.34,21:953.21,22:951.78,23:950.46,24:945.34,27:943.47,28:938.19,29:941.63,30:940.57},
 11:{3:943.69,4:940.53,5:945.13,6:945.60,7:940.84,10:946.24,11:940.85,12:936.89,13:932.37,14:925.63,17:932.63,18:919.82,19:929.26,20:931.36,21:929.00,24:937.36,25:939.57,26:937.15,27:930.89,28:929.14},
 12:{1:928.16,2:927.95,3:925.37,4:919.46,5:918.15,9:920.02,10:926.89,11:923.99,12:916.90,15:912.66,16:912.03,17:913.74,18:917.45,19:914.99,22:909.90,23:908.40,24:906.44,26:905.04,29:904.54,30:911.18},
}
D2026 = {
 1: {2:907.13,5:901.55,6:905.14,7:896.82,8:895.33,9:896.89,12:895.54,13:885.71,14:883.96,15:882.74,16:884.57,19:887.01,20:888.66,21:889.54,22:878.21,23:872.22,26:870.71,27:862.98,28:862.17,29:857.95,30:858.45},
 2: {2:865.10,3:868.52,4:859.53,5:857.59,6:865.67,9:859.66,10:854.25,11:856.06,12:856.38,13:854.41,16:863.50,17:862.91,18:868.24,19:863.29,20:866.74,23:867.13,24:867.29,25:865.36,26:857.58,27:861.19},
 3: {2:871.41,3:884.21,4:906.32,5:895.14,6:907.66,9:921.76,10:916.36,11:893.69,12:895.86,13:909.94,16:913.98,17:909.11,18:906.15,19:912.41,20:920.52,23:923.67,24:915.15,25:915.76,26:913.83,27:923.25,30:929.90,31:931.57},
 4: {1:927.46,2:915.95,6:922.17,7:914.47,8:922.59,9:895.28,10:894.17,13:890.33,14:899.39,15:886.97,16:886.09,17:886.32,20:876.32,21:881.22,22:887.79,23:889.87,24:892.18,27:895.07,28:894.18,29:896.03,30:901.76},
 5: {4:903.05,5:910.01,6:905.36,7:892.83,8:887.71,11:890.89,12:894.25,13:899.91,14:889.19,15:891.00,18:906.68,19:901.59,20:907.51,22:899.68,25:899.86,26:893.25,27:894.67,28:894.79,29:892.89},
 6: {1:890.64,2:892.91,3:888.36,4:894.29,5:894.99,8:910.29,9:918.91,10:916.39,11:915.97,12:909.02,15:899.30,16:890.13,17:886.53,18:883.46,19:897.19,22:900.60,23:905.78,24:915.58,25:921.42,26:916.97,30:922.34},
 7: {1:922.21,2:927.35,3:921.70},
}

EMBEDDED = {2025: D2025, 2026: D2026}


def _flatten(year, months):
    """{month: {day: value}} -> {date: value}."""
    out = {}
    for m, days in months.items():
        for d, v in days.items():
            out[dt.date(year, m, d)] = v
    return out


# Runtime table. Starts as the embedded data; ensure_years() may extend or
# replace entries with values fetched from the SII.
_TABLE = {}
_SOURCE = {}  # year -> 'embedded' | 'sii' | 'cache'

for _y, _months in EMBEDDED.items():
    _TABLE.update(_flatten(_y, _months))
    _SOURCE[_y] = 'embedded'


# ---------------------------------------------------------------- parsing ----

_MONTHS = {
    'ene': 1, 'feb': 2, 'mar': 3, 'abr': 4, 'may': 5, 'jun': 6,
    'jul': 7, 'ago': 8, 'sep': 9, 'set': 9, 'oct': 10, 'nov': 11, 'dic': 12,
}

_RE_ROW = re.compile(r'<tr[^>]*>(.*?)</tr>', re.I | re.S)
_RE_CELL = re.compile(r'<t[dh][^>]*>(.*?)</t[dh]>', re.I | re.S)
_RE_TAG = re.compile(r'<[^>]+>')
_RE_WS = re.compile(r'\s+')


def _text(cell_html):
    txt = _RE_TAG.sub(' ', cell_html)
    txt = html.unescape(txt).replace('\xa0', ' ')
    return _RE_WS.sub(' ', txt).strip()


def _rows(page):
    """HTML -> list of rows, each a list of cell strings."""
    return [[_text(c) for c in _RE_CELL.findall(row)] for row in _RE_ROW.findall(page)]


def _month_of(label):
    key = label.strip().lower()[:3]
    return _MONTHS.get(key)


def _number(raw):
    """Chilean-formatted decimal -> float, or None.

    Handles '996,46', '1.011,82' and '996.46'. A lone dot is read as a decimal
    point only when it looks like one (<= 2 trailing digits).
    """
    s = raw.strip()
    if not s:
        return None
    s = re.sub(r'[^0-9,.\-]', '', s)
    if not s or not re.search(r'\d', s):
        return None
    if ',' in s and '.' in s:
        s = s.replace('.', '').replace(',', '.')      # 1.011,82
    elif ',' in s:
        s = s.replace(',', '.')                        # 996,46
    elif s.count('.') == 1 and len(s.split('.')[1]) > 2:
        s = s.replace('.', '')                         # 1.011 -> thousands
    try:
        return float(s)
    except ValueError:
        return None


def parse_year_html(page, year):
    """Parse an SII yearly page into {month: {day: value}}.

    Accepts either orientation: months as columns with days down the rows, or
    months as rows with days across the columns.
    """
    rows = _rows(page)
    if not rows:
        raise DolarParseError('no <tr> rows found in the page')

    table = _parse_months_as_columns(rows, year) or _parse_months_as_rows(rows, year)
    if not table:
        raise DolarParseError(
            'no table with month names was found; the page layout probably changed')

    total = sum(len(v) for v in table.values())
    if total == 0:
        raise DolarParseError('month headers found but no values under them')
    return table


def _collect(table, year, month, day, value):
    if value is None or not (MIN_PLAUSIBLE <= value <= MAX_PLAUSIBLE):
        return
    try:
        dt.date(year, month, day)
    except ValueError:
        return  # 31 Feb and friends: the grid is rectangular, the month is not
    table.setdefault(month, {})[day] = value


def _parse_months_as_columns(rows, year):
    for header_idx, row in enumerate(rows):
        col_month = {i: m for i, c in enumerate(row) if (m := _month_of(c))}
        if len(col_month) < 6:
            continue
        table = {}
        for data in rows[header_idx + 1:]:
            if not data:
                continue
            day = _number(data[0])
            if day is None or not (1 <= day <= 31) or day != int(day):
                continue
            day = int(day)
            for i, cell in enumerate(data):
                if i in col_month:
                    _collect(table, year, col_month[i], day, _number(cell))
        if table:
            return table
    return None


def _parse_months_as_rows(rows, year):
    for header_idx, row in enumerate(rows):
        col_day = {}
        for i, c in enumerate(row):
            n = _number(c)
            if n is not None and n == int(n) and 1 <= n <= 31:
                col_day[i] = int(n)
        if len(col_day) < 20:
            continue
        table = {}
        for data in rows[header_idx + 1:]:
            if not data:
                continue
            month = _month_of(data[0])
            if not month:
                continue
            for i, cell in enumerate(data):
                if i in col_day:
                    _collect(table, year, month, col_day[i], _number(cell))
        if table:
            return table
    return None


# ------------------------------------------------------------ validation ----

def check_against_embedded(year, table):
    """Compare a parsed year against the embedded data.

    Returns (shared, mismatches). A non-empty mismatch list means the parse is
    wrong, not that the SII changed a published value: those are final.
    """
    if year not in EMBEDDED:
        return 0, []
    known = _flatten(year, EMBEDDED[year])
    fetched = _flatten(year, table)
    shared = 0
    mismatches = []
    for date, expected in sorted(known.items()):
        got = fetched.get(date)
        if got is None:
            continue
        shared += 1
        if abs(got - expected) > 0.005:
            mismatches.append((date, expected, got))
    return shared, mismatches


def _validate(year, table, complete_expected):
    shared, mismatches = check_against_embedded(year, table)
    if mismatches:
        head = '; '.join(f'{d}: esperado {e:.2f}, leido {g:.2f}' for d, e, g in mismatches[:3])
        raise DolarParseError(
            f'{len(mismatches)} de {shared} valores no coinciden con la tabla embebida '
            f'de {year} ({head}). El parser leyo la pagina mal.')
    total = sum(len(v) for v in table.values())
    if complete_expected and total < MIN_DAYS_COMPLETE_YEAR:
        raise DolarParseError(
            f'{year} es un anio cerrado pero solo se leyeron {total} valores '
            f'(se esperan al menos {MIN_DAYS_COMPLETE_YEAR})')
    return total, shared


# ----------------------------------------------------------------- cache ----

def cache_dir():
    env = os.environ.get('CRYPTO_DECLARACION_SII_CACHE')
    if env:
        return Path(env)
    return Path.home() / '.cache' / 'crypto-declaracion-sii'


def _cache_path(year):
    return cache_dir() / f'dolar{year}.json'


def _cache_read(year, today):
    path = _cache_path(year)
    try:
        blob = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if year >= today.year:  # a closed year never changes; the current one does
        try:
            stamp = dt.datetime.fromisoformat(blob['fetched_at'])
        except (KeyError, ValueError):
            return None
        if (dt.datetime.now() - stamp).total_seconds() > CACHE_TTL_HOURS * 3600:
            return None
    table = {}
    for key, value in blob.get('values', {}).items():
        m, d = key.split('-')
        table.setdefault(int(m), {})[int(d)] = float(value)
    return table or None


def _cache_write(year, table):
    path = _cache_path(year)
    values = {f'{m}-{d}': v for m, days in table.items() for d, v in days.items()}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(
            {'year': year, 'fetched_at': dt.datetime.now().isoformat(), 'values': values},
            ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass  # a read-only cache dir must not break the run


# ----------------------------------------------------------------- fetch ----

def download(year, timeout=FETCH_TIMEOUT):
    """GET the SII page for a year and return its decoded HTML."""
    url = SII_URL.format(year=year)
    req = urllib.request.Request(url, headers={
        'User-Agent': _USER_AGENT,
        'Accept': 'text/html,application/xhtml+xml',
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    for encoding in ('utf-8', 'iso-8859-1', 'cp1252'):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace')


def fetch_year(year, timeout=FETCH_TIMEOUT, today=None):
    """Download, parse and validate one year. Raises on any failure."""
    today = today or dt.date.today()
    table = parse_year_html(download(year, timeout), year)
    _validate(year, table, complete_expected=year < today.year)
    return table


def load_year(year, offline=False, refresh=False, today=None):
    """Resolve one year to (table, origin).

    Order: cache, then the SII, then the embedded table. Origin is one of
    'cache', 'sii', 'embedded' or None when the year cannot be resolved.
    """
    today = today or dt.date.today()
    if not offline and not refresh:
        cached = _cache_read(year, today)
        if cached:
            return cached, 'cache'
    if not offline:
        try:
            table = fetch_year(year, today=today)
        except (urllib.error.URLError, OSError, DolarParseError):
            table = None
        if table:
            _cache_write(year, table)
            return table, 'sii'
    if year in EMBEDDED:
        return EMBEDDED[year], 'embedded'
    return None, None


def ensure_years(years, offline=False, refresh=False, today=None):
    """Make sure the runtime table covers every year given.

    Returns {year: origin}, origin None for years that stayed uncovered. Never
    raises: a year that cannot be resolved simply makes dolar() raise later, at
    the date that actually needs it.
    """
    report = {}
    for year in sorted(set(years)):
        table, origin = load_year(year, offline=offline, refresh=refresh, today=today)
        if table:
            _TABLE.update(_flatten(year, table))
            _SOURCE[year] = origin
        report[year] = origin
    return report


def sources():
    """{year: origin} for everything currently loaded."""
    return dict(_SOURCE)


def coverage():
    """(first, last) date currently covered, or (None, None)."""
    if not _TABLE:
        return None, None
    keys = sorted(_TABLE)
    return keys[0], keys[-1]


# ---------------------------------------------------------------- lookup ----

def _as_date(value):
    if hasattr(value, 'date') and not isinstance(value, dt.date):
        return value.date()
    if isinstance(value, dt.datetime):
        return value.date()
    return value


def dolar(date, max_stale_days=MAX_STALE_DAYS):
    """Observed dollar for a date, filling non-publication days forward.

    Raises DolarUnavailable when no published value is close enough behind the
    date. Silence here would mean converting to CLP at a rate from another year.
    """
    d = _as_date(date)
    if not _TABLE:
        raise DolarUnavailable('no hay tabla de Dolar Observado cargada')

    if d.year not in _SOURCE:
        raise DolarUnavailable(
            f'{d}: no hay valores del Dolar Observado para {d.year}. '
            f'Anios cargados: {sorted(_SOURCE)}. '
            f'Corre con conexion a internet para bajarlos de {SII_URL.format(year=d.year)}, '
            f'o agrega la tabla a dolar_sii.py.')

    probe, first = d, min(_TABLE)
    while probe not in _TABLE and probe >= first:
        probe -= dt.timedelta(days=1)
    if probe < first:
        raise DolarUnavailable(
            f'{d}: es anterior al primer valor publicado que se tiene ({first}).')

    gap = (d - probe).days
    if gap > max_stale_days:
        raise DolarUnavailable(
            f'{d}: el ultimo valor publicado disponible es del {probe} ({gap} dias antes). '
            f'La tabla de {d.year} esta incompleta o desactualizada; '
            f'actualizala desde {SII_URL.format(year=d.year)}.')
    return _TABLE[probe]


# ------------------------------------------------------------------- cli ----

def _cmd_verify(year):
    print(f'Bajando {SII_URL.format(year=year)} ...')
    try:
        table = parse_year_html(download(year), year)
    except (urllib.error.URLError, OSError) as exc:
        print(f'ERROR de red: {exc}')
        return 1
    except DolarParseError as exc:
        print(f'ERROR de parseo: {exc}')
        return 1

    total = sum(len(v) for v in table.values())
    shared, mismatches = check_against_embedded(year, table)
    print(f'Valores leidos: {total}')
    if year in EMBEDDED:
        print(f'Comparados contra la tabla embebida: {shared}')
        if mismatches:
            print(f'DISCREPANCIAS: {len(mismatches)}')
            for date, expected, got in mismatches[:10]:
                print(f'  {date}: embebido {expected:.2f} != leido {got:.2f}')
            return 1
        print('Todos coinciden. El parser lee bien esta pagina.')
    else:
        print('Sin tabla embebida para este anio: no hay contra que cruzar.')
        muestra = sorted((m, d, v) for m, days in table.items() for d, v in days.items())[:5]
        for m, d, v in muestra:
            print(f'  {year}-{m:02d}-{d:02d}: {v:.2f}')
    return 0


def main():
    import argparse
    ap = argparse.ArgumentParser(description='Dolar Observado del SII: descarga y verificacion.')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--verify', type=int, metavar='ANIO',
                   help='baja el anio y lo compara contra la tabla embebida')
    g.add_argument('--refresh', type=int, metavar='ANIO',
                   help='baja el anio y lo deja en cache')
    g.add_argument('--show-cache', action='store_true', help='muestra la cache en disco')
    args = ap.parse_args()

    if args.show_cache:
        d = cache_dir()
        print(f'Cache: {d}')
        for path in sorted(d.glob('dolar*.json')) if d.exists() else []:
            print(f'  {path.name}  {path.stat().st_size} bytes')
        return 0
    if args.verify:
        return _cmd_verify(args.verify)

    table, origin = load_year(args.refresh, refresh=True)
    if origin in (None, 'embedded'):
        print(f'No se pudo bajar {args.refresh} del SII (origen: {origin}).')
        return 1
    print(f'{args.refresh}: {sum(len(v) for v in table.values())} valores en cache ({origin}).')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
