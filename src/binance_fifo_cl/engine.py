"""FIFO tax engine for Binance exports, Chilean tax rules.

Methodology:
  - Stablecoins excluded from FIFO inventory and treated as USD cash.
  - 1 USDT = 1 USD.
  - CLP conversion at the SII dolar observado of each transaction date.
  - Crypto-to-crypto swaps are disposals at market value.
  - Free income (airdrops, staking, distributions) enters at market value on receipt.
  - No IPC restatement (Pro Pyme regime).

See docs/methodology.md for the reasoning and the regulatory references.
This software produces a calculation, not tax advice.
"""
import argparse
import sys
from collections import defaultdict, deque
from pathlib import Path

import numpy as np
import pandas as pd

from .dolar_sii import DolarUnavailable, dolar, ensure_years

STABLES = {'USDT', 'USDC', 'USD1', 'FDUSD', 'BUSD'}

# Binance export filenames vary by language and export date, so files are
# matched by substring instead of exact name.
PATTERNS = {
    'master': ['transacciones', 'transaction'],
    'convert': ['convert'],
    'loans': ['prestamos', 'loan-history', 'borrow'],
    'repayments': ['pagos', 'repay'],
    'liquidation': ['liquidacion', 'liquidation'],
    'c2c': ['c2c', 'p2p'],
}


def find_file(folder, keys, required=True):
    """Return the first CSV in `folder` whose name contains any of `keys`."""
    for path in sorted(Path(folder).glob('*.csv')):
        low = path.name.lower()
        if any(k in low for k in keys):
            return path
    if required:
        raise FileNotFoundError(
            f'No CSV matching {keys} in {folder}. Rename the export or pass an explicit path.')
    return None


def run(input_dir, output_dir, offline=False, refresh_dolar=False):
    UP = str(Path(input_dir)) + '/'
    OUT = Path(output_dir)
    OUT.mkdir(parents=True, exist_ok=True)

    # ---------- load master ----------
    m = pd.read_csv(find_file(UP, PATTERNS['master']), encoding='utf-8-sig')
    m.columns = ['user', 'time', 'account', 'op', 'coin', 'change', 'remark']
    m['time'] = pd.to_datetime(m['time'])
    m['change'] = pd.to_numeric(m['change'], errors='coerce')
    m = m.sort_values('time').reset_index(drop=True)

    conv = pd.read_csv(find_file(UP, PATTERNS['convert']), encoding='utf-8-sig')
    conv.columns = ['time', 'wallet', 'pair', 'type', 'sell', 'buy', 'price', 'price_inv', 'updated', 'status']
    conv['time'] = pd.to_datetime(conv['time'])
    conv = conv[conv.status == 'Successful'].sort_values('time').reset_index(drop=True)

    loans = pd.read_csv(find_file(UP, PATTERNS['loans']), encoding='utf-8-sig')
    loans.columns = ['time', 'coin', 'amount', 'col_coin', 'col_amt', 'ltv', 'status']
    loans['time'] = pd.to_datetime(loans['time'])

    pagos = pd.read_csv(find_file(UP, PATTERNS['repayments']), encoding='utf-8-sig')
    pagos.columns = ['time', 'coin', 'paid', 'remaining', 'col_coin', 'col_return', 'status']
    pagos['time'] = pd.to_datetime(pagos['time'])


    def split_amt(s):
        """'5.81182060 THETA' -> (5.8118206, 'THETA')"""
        parts = str(s).strip().split()
        return float(parts[0]), parts[1]


    # ---------- price table: coin -> sorted [(ts, price_usdt)] ----------
    prices = defaultdict(list)

    # from master spot trades: pair Buy/Spend and Sold/Revenue by timestamp
    sp = m[m.op.isin(['Transaction Buy', 'Transaction Spend', 'Transaction Sold', 'Transaction Revenue'])]
    for ts, g in sp.groupby('time'):
        buy = g[(g.op == 'Transaction Buy')]
        spend = g[(g.op == 'Transaction Spend')]
        sold = g[(g.op == 'Transaction Sold')]
        rev = g[(g.op == 'Transaction Revenue')]
        if len(buy) and len(spend):
            coins = buy.groupby('coin').change.sum()
            usdt = -spend[spend.coin.isin(STABLES)].change.sum()
            if len(coins) == 1 and usdt > 0:
                c, q = coins.index[0], coins.iloc[0]
                if c not in STABLES and q > 0:
                    prices[c].append((ts, usdt / q))
        if len(sold) and len(rev):
            coins = -sold.groupby('coin').change.sum()
            usdt = rev[rev.coin.isin(STABLES)].change.sum()
            if len(coins) == 1 and usdt > 0:
                c, q = coins.index[0], coins.iloc[0]
                if c not in STABLES and q > 0:
                    prices[c].append((ts, usdt / q))

    # from convert legs vs stables
    for r in conv.itertuples():
        sq, sc = split_amt(r.sell)
        bq, bc = split_amt(r.buy)
        if sc in STABLES and bc not in STABLES and bq > 0:
            prices[bc].append((r.time, sq / bq))
        elif bc in STABLES and sc not in STABLES and sq > 0:
            prices[sc].append((r.time, bq / sq))

    for c in prices:
        prices[c].sort()

    def px(coin, ts):
        """Nearest known USDT price for coin at ts. None if no data."""
        ser = prices.get(coin)
        if not ser:
            return None
        best, bd = None, None
        for t, p in ser:
            d = abs((t - ts).total_seconds())
            if bd is None or d < bd:
                bd, best = d, p
        return best

    # ---------- classify pagos: cash vs collateral ----------
    rep_rows = m[m.op == 'Flexible Loan - Repayment'].copy()
    rep_rows['used'] = False
    pagos = pagos.sort_values('time').reset_index(drop=True)
    pagos['mode'] = 'collateral'
    for i, r in pagos.iterrows():
        win = rep_rows[(~rep_rows.used) & (abs((rep_rows.time - r.time).dt.total_seconds()) <= 120)
                       & (abs(-rep_rows.change - r.paid) < 0.01)]
        if len(win):
            rep_rows.loc[win.index[0], 'used'] = True
            pagos.loc[i, 'mode'] = 'cash'

    # ---------- build event list ----------
    # event: dict(time, kind, coin, qty, usd_value, note)
    # kinds: BUY, SELL, INCOME, DEPOSIT, SWAP_OUT/SWAP_IN, FEE, WITHDRAW_COST, EXPENSE
    events = []

    def ev(time, kind, coin, qty, usd, note=''):
        events.append(dict(time=time, kind=kind, coin=coin, qty=qty, usd=usd, note=note))

    # 1) spot trades (master, all accounts)
    for ts, g in sp.groupby('time'):
        buy = g[g.op == 'Transaction Buy']; spend = g[g.op == 'Transaction Spend']
        sold = g[g.op == 'Transaction Sold']; rev = g[g.op == 'Transaction Revenue']
        if len(buy) and len(spend):
            usdt = -spend[spend.coin.isin(STABLES)].change.sum()
            tot_q = buy.groupby('coin').change.sum()
            base_val = usdt if usdt > 0 else sum((px(c, ts) or 0) * q for c, q in tot_q.items())
            for c, q in tot_q.items():
                if c in STABLES or q <= 0:
                    continue
                share = ((px(c, ts) or 0) * q / base_val) if (usdt <= 0 or len(tot_q) > 1) and base_val else 1.0
                ev(ts, 'BUY', c, q, usdt * share if usdt > 0 else (px(c, ts) or 0) * q, 'spot buy')
            # spend of non-stable quote (coin-quoted pairs): disposal at market
            for r in spend[~spend.coin.isin(STABLES)].itertuples():
                ev(ts, 'SELL', r.coin, -r.change, (px(r.coin, ts) or 0) * (-r.change), 'spot spend (quote coin)')
        if len(sold) and len(rev):
            usdt = rev[rev.coin.isin(STABLES)].change.sum()
            tot_q = -sold.groupby('coin').change.sum()
            base_val = sum((px(c, ts) or 0) * q for c, q in tot_q.items()) or 1
            for c, q in tot_q.items():
                if c in STABLES or q <= 0:
                    continue
                share = ((px(c, ts) or 0) * q / base_val) if len(tot_q) > 1 else 1.0
                ev(ts, 'SELL', c, q, (usdt * share) if usdt > 0 else (px(c, ts) or 0) * q, 'spot sell')
            for r in rev[~rev.coin.isin(STABLES)].itertuples():
                ev(ts, 'BUY', r.coin, r.change, (px(r.coin, ts) or 0) * r.change, 'spot revenue (quote coin)')

    # 2) converts (paired file)
    for r in conv.itertuples():
        sq, sc = split_amt(r.sell)
        bq, bc = split_amt(r.buy)
        if sc in STABLES and bc in STABLES:
            continue
        if sc in STABLES:
            ev(r.time, 'BUY', bc, bq, sq, 'convert buy')
        elif bc in STABLES:
            ev(r.time, 'SELL', sc, sq, bq, 'convert sell')
        else:
            val = None
            ps, pb = px(sc, r.time), px(bc, r.time)
            if ps: val = ps * sq
            elif pb: val = pb * bq
            else: val = 0.0
            ev(r.time, 'SELL', sc, sq, val, f'convert swap out {sc}->{bc}')
            ev(r.time, 'BUY', bc, bq, val, f'convert swap in {sc}->{bc}')

    # 3) SOL<->BNSOL, ETH->WBETH swaps at market
    ss = m[m.op == 'SOL Staking - Purchase']
    for ts, g in ss.groupby('time'):
        out = g[g.change < 0]; inn = g[g.change > 0]
        val = 0.0
        for r in out.itertuples():
            val += (px(r.coin, ts) or 0) * (-r.change)
        if val == 0:
            for r in inn.itertuples():
                val += (px(r.coin, ts) or 0) * r.change
        for r in out.itertuples():
            ev(ts, 'SELL', r.coin, -r.change, val, 'SOL staking swap out')
        for r in inn.itertuples():
            ev(ts, 'BUY', r.coin, r.change, val, 'SOL staking swap in')

    wb = m[m.op == 'WBETH2.0 - Staking']
    for ts, g in wb.groupby('time'):
        out = g[g.change < 0]; inn = g[g.change > 0]
        val = sum((px(r.coin, ts) or 0) * (-r.change) for r in out.itertuples())
        for r in out.itertuples():
            ev(ts, 'SELL', r.coin, -r.change, val, 'WBETH swap out')
        for r in inn.itertuples():
            ev(ts, 'BUY', r.coin, r.change, val, 'WBETH swap in')

    # 4) income events (market value on receipt) - includes stable income (direct USD income)
    income_ops = ['Simple Earn Flexible Interest', 'BNSOL Staking - Extra Rewards',
                  'HODLer Airdrops Distribution', 'Earn - Airdrop Distribution',
                  'Crypto Box', 'Distribution']
    for r in m[m.op.isin(income_ops) & (m.change > 0)].itertuples():
        if r.coin in STABLES:
            ev(r.time, 'INCOME_USD', r.coin, r.change, r.change, r.op)
        else:
            p = px(r.coin, r.time) or 0
            ev(r.time, 'INCOME', r.coin, r.change, p * r.change, r.op)

    # 5) deposits / external receipts (aporte en especie at market value)
    dep_ops = ['Deposit', 'Send', 'Buy Crypto With Fiat']
    for r in m[m.op.isin(dep_ops) & (m.change > 0)].itertuples():
        if r.coin in STABLES:
            continue  # USD cash in, no FIFO
        p = px(r.coin, r.time) or 0
        kind = 'BUY' if r.op == 'Buy Crypto With Fiat' else 'DEPOSIT'
        ev(r.time, kind, r.coin, r.change, p * r.change, r.op)

    # 6) withdrawals of non-stables (exit at cost, no tax result: own wallet)
    for r in m[(m.op == 'Withdraw') & (m.change < 0) & (~m.coin.isin(STABLES))].itertuples():
        ev(r.time, 'WITHDRAW_COST', r.coin, -r.change, 0.0, 'withdraw own wallet')

    # 7) fees paid in non-stable coins: consume at FIFO cost, cost = deductible expense
    for r in m[(m.op == 'Transaction Fee') & (~m.coin.isin(STABLES)) & (m.change < 0)].itertuples():
        ev(r.time, 'FEE_COIN', r.coin, -r.change, 0.0, 'trade fee in coin')

    # dust / small assets: BTC -> BNB tiny swap
    for ts, g in m[m.op == 'Small Assets Exchange BNB'].groupby('time'):
        for r in g[g.change < 0].itertuples():
            val = (px(r.coin, ts) or 0) * (-r.change)
            ev(ts, 'SELL', r.coin, -r.change, val, 'dust')
        for r in g[g.change > 0].itertuples():
            ev(ts, 'BUY', r.coin, r.change, val, 'dust in')

    # 8) index auto-invest redemption: coins in at market value; net vs 204 USDT invested = result
    red = m[m.op == 'Index-Auto-Investment - Redeem Positions']
    auto_cost = -m[m.op.isin(['Auto-Invest Transaction', 'Auto-Invest - Deduct Asset'])].change.sum()
    red_val = 0.0
    for r in red.itertuples():
        if r.coin in STABLES:
            continue
        p = px(r.coin, r.time) or 0
        red_val += p * r.change
        ev(r.time, 'BUY', r.coin, r.change, p * r.change, 'index redeem')
    if len(red):
        ts0 = red.time.iloc[0]
        ev(ts0, 'PNL_USD', 'INDEX', 0.0, red_val - auto_cost, 'auto-invest index result')

    # 9) forced liquidations, read from the dedicated liquidation export
    LIQ = []
    liq_path = find_file(UP, PATTERNS['liquidation'], required=False)
    if liq_path is not None:
        lq = pd.read_csv(liq_path, encoding='utf-8-sig')
        lq.columns = ['time', 'ltv', 'start_price', 'loan_coin', 'col_coin',
                      'col_liquidated', 'insurance_fee', 'col_remaining',
                      'col_returned', 'debt', 'status']
        lq = lq[lq.status.str.upper() == 'LIQUIDATED']
        for col in ['col_liquidated', 'insurance_fee', 'debt']:
            lq[col] = pd.to_numeric(lq[col], errors='coerce').fillna(0.0)
        LIQ = [(r.time, r.col_coin, r.col_liquidated, r.debt, r.insurance_fee)
               for r in lq.itertuples() if r.col_liquidated > 0]
    for t, c, q, debt, fee in LIQ:
        ts = pd.Timestamp(t)
        ev(ts, 'SELL', c, q, debt, 'forced liquidation (debt cancelled)')
        if fee:
            ev(ts, 'EXPENSE_USD', 'USDT', 0.0, fee, 'liquidation insurance fee')

    # 10) repay-with-collateral: units consumed = paid / market price at pago date
    for r in pagos[pagos['mode'] == 'collateral'].itertuples():
        p = px(r.col_coin, r.time)
        if p and p > 0:
            ev(r.time, 'SELL', r.col_coin, r.paid / p, r.paid, 'loan repay with collateral')
        else:
            print('WARN: sin precio para', r.col_coin, r.time)

    # 11) loan interest: total cancelled - total borrowed, allocated pro rata by cancellation
    total_borrowed = loans.amount.sum()
    total_cancel = pagos.paid.sum() + sum(x[3] for x in LIQ)
    interest_total = total_cancel - total_borrowed
    rate = interest_total / total_cancel
    for r in pagos.itertuples():
        ev(r.time, 'EXPENSE_USD', 'USDT', 0.0, r.paid * rate, 'loan interest (pro rata)')
    for t, c, q, debt, fee in LIQ:
        ev(pd.Timestamp(t), 'EXPENSE_USD', 'USDT', 0.0, debt * rate, 'loan interest (pro rata liq)')

    # 12) futures daily PnL (USD-M), incl fees/funding/insurance/rebates
    fut_ops = ['Realized Profit and Loss', 'Fee', 'Funding Fee', 'Insurance Fund Refund',
               'Futures Referral Rebate', 'Strategy Trading Fee Refund']
    fut = m[(m.account == 'USD-M Futures') & (m.op.isin(fut_ops))].copy()
    # BNB-denominated futures fees valued at market
    fut['usd'] = np.where(fut.coin.isin(STABLES), fut.change,
                          [row.change * (px(row.coin, row.time) or 0) for row in fut.itertuples()])
    fut['d'] = fut.time.dt.normalize()
    for d, g in fut.groupby('d'):
        ev(d + pd.Timedelta(hours=23, minutes=59), 'PNL_USD', 'FUT', 0.0, g.usd.sum(), 'futures daily net')

    # ---------- dolar observado ----------
    # Resolve every year the data touches before converting anything: the SII
    # page first, the embedded table as fallback.
    years = {e['time'].year for e in events}
    origins = ensure_years(years, offline=offline, refresh=refresh_dolar)
    print('\n=== DOLAR OBSERVADO (SII) ===')
    for year in sorted(origins):
        label = {'sii': 'descargado del SII', 'cache': 'cache local',
                 'embedded': 'tabla embebida'}.get(origins[year], 'SIN DATOS')
        print(f'  {year}: {label}')
    faltan = [y for y, o in origins.items() if o is None]
    if faltan:
        print(f'  AVISO: sin valores para {faltan}. El calculo se detendra al '
              f'llegar a una fecha de esos anios.')

    # ---------- FIFO ----------
    events.sort(key=lambda e: e['time'])
    lots = defaultdict(deque)  # coin -> deque of [qty, unit_usd, acq_date]
    rows = []                  # realized results / income / expenses
    warns = []

    for e in events:
        t, k, c, q, usd = e['time'], e['kind'], e['coin'], e['qty'], e['usd']
        fx = dolar(t)
        if k in ('BUY', 'DEPOSIT', 'INCOME'):
            unit = (usd / q) if q else 0.0
            lots[c].append([q, unit, t])
            if k == 'INCOME':
                rows.append(dict(time=t, tipo='INGRESO', coin=c, qty=q, usd=usd,
                                 clp=usd * fx, note=e['note']))
            if k == 'DEPOSIT':
                rows.append(dict(time=t, tipo='APORTE_ESPECIE', coin=c, qty=q, usd=usd,
                                 clp=usd * fx, note=e['note']))
        elif k == 'INCOME_USD':
            rows.append(dict(time=t, tipo='INGRESO', coin=c, qty=q, usd=usd, clp=usd * fx, note=e['note']))
        elif k == 'PNL_USD':
            rows.append(dict(time=t, tipo='FUTUROS' if c == 'FUT' else 'OTROS_PNL',
                             coin=c, qty=0, usd=usd, clp=usd * fx, note=e['note']))
        elif k == 'EXPENSE_USD':
            rows.append(dict(time=t, tipo='GASTO', coin=c, qty=0, usd=-usd, clp=-usd * fx, note=e['note']))
        elif k in ('SELL', 'WITHDRAW_COST', 'FEE_COIN'):
            need = q
            cost_clp = 0.0
            cost_usd = 0.0
            dq = lots[c]
            while need > 1e-12 and dq:
                lot = dq[0]
                take = min(lot[0], need)
                cost_clp += take * lot[1] * dolar(lot[2])
                cost_usd += take * lot[1]
                lot[0] -= take
                need -= take
                if lot[0] <= 1e-12:
                    dq.popleft()
            if need > 1e-9:
                # phantom: deemed acquisition at market (zero result on that slice)
                p = px(c, t) or (usd / q if q else 0)
                cost_clp += need * p * fx
                cost_usd += need * p
                warns.append(f'{t} overconsume {c}: {need:.8f} units (evento: {e["note"]})')
                need = 0
            if k == 'SELL':
                rows.append(dict(time=t, tipo='ENAJENACION', coin=c, qty=q, usd=usd - cost_usd,
                                 clp=usd * fx - cost_clp, note=e['note']))
            elif k == 'FEE_COIN':
                rows.append(dict(time=t, tipo='GASTO', coin=c, qty=q, usd=-cost_usd,
                                 clp=-cost_clp, note=e['note']))
            # WITHDRAW_COST: exits at cost, no result

    res = pd.DataFrame(rows)
    res['year'] = res.time.dt.year
    # ---- capital flows: what entered and left the platform, in CLP ----
    flows = []
    c2c_path = find_file(UP, PATTERNS['c2c'], required=False)
    if c2c_path is not None:
        cc = pd.read_csv(c2c_path, encoding='utf-8-sig')
        cc.columns = ['order', 'side', 'asset', 'fiat', 'total', 'price', 'qty', 'exch',
                      'maker_fee', 'taker_fee', 'counterparty', 'status', 'time']
        cc['time'] = pd.to_datetime(cc['time'])
        cc['total'] = pd.to_numeric(cc['total'], errors='coerce')
        cc = cc[(cc.status.str.lower() == 'completed') & cc.total.notna()]
        for r in cc.itertuples():
            flows.append(dict(time=r.time,
                              direction='IN' if str(r.side).lower() == 'buy' else 'OUT',
                              concept='P2P', coin=r.asset, qty=r.qty, clp=abs(r.total),
                              ref=str(r.order)))

    card = m[(m.op == 'Buy Crypto With Fiat') & (m.change > 0)]
    for r in card.itertuples():
        val = r.change if r.coin in STABLES else (px(r.coin, r.time) or 0) * r.change
        flows.append(dict(time=r.time, direction='IN', concept='Card purchase', coin=r.coin,
                          qty=r.change, clp=val * dolar(r.time), ref=''))

    dep = m[(m.op.isin(['Deposit', 'Send'])) & (m.change > 0)]
    for r in dep.itertuples():
        val = r.change if r.coin in STABLES else (px(r.coin, r.time) or 0) * r.change
        flows.append(dict(time=r.time, direction='IN', concept='On-chain deposit', coin=r.coin,
                          qty=r.change, clp=val * dolar(r.time), ref=''))

    wd = m[(m.op == 'Withdraw') & (m.change < 0)]
    for r in wd.itertuples():
        q = -r.change
        val = q if r.coin in STABLES else (px(r.coin, r.time) or 0) * q
        flows.append(dict(time=r.time, direction='OUT', concept='On-chain withdrawal',
                          coin=r.coin, qty=q, clp=val * dolar(r.time), ref=''))

    fl = pd.DataFrame(flows)
    if len(fl):
        fl = fl.sort_values('time')
        fl.to_csv(OUT / 'capital_flows.csv', index=False)
        fl['year'] = fl.time.dt.year
        print('\n=== FLUJOS DE CAPITAL (CLP) ===')
        print(fl.pivot_table(index='concept', columns='year', values='clp',
                             aggfunc='sum').fillna(0).round(0).to_string())

    res.to_csv(OUT / 'results.csv', index=False)

    print('=== WARNINGS ===')
    for w in warns:
        print(w)
    print(f'\nInteres total prestamo: {interest_total:.2f} USDT (tasa prorrateo {rate*100:.3f}%)')
    print('\n=== RESULTADO POR TIPO Y AÑO (CLP) ===')
    print(res.pivot_table(index='tipo', columns='year', values='clp', aggfunc='sum').round(0).to_string())
    print('\n=== TOTAL POR AÑO (CLP) ===')
    print(res.groupby('year').clp.sum().round(0).to_string())

    # inventario final con costo FIFO
    print('\n=== INVENTARIO FINAL (no-stables) qty | costo USD | costo CLP ===')
    inv = []
    for c, dq in lots.items():
        tot = sum(l[0] for l in dq)
        if tot > 1e-4:
            cu = sum(l[0]*l[1] for l in dq)
            cc = sum(l[0]*l[1]*dolar(l[2]) for l in dq)
            inv.append((c, tot, cu, cc))
            print(f'{c:8s} {tot:18.8f} {cu:14.2f} {cc:16.0f}')
    print('TOTAL costo CLP inventario:', round(sum(x[3] for x in inv)))
    pd.DataFrame(inv, columns=['coin','qty','cost_usd','cost_clp']).to_csv(OUT / 'final_inventory.csv', index=False)

    return res


def main():
    ap = argparse.ArgumentParser(
        description='FIFO tax calculation over Binance CSV exports, Chilean rules.')
    ap.add_argument('-i', '--input', required=True, help='folder with the Binance CSV exports')
    ap.add_argument('-o', '--output', default='output', help='folder for results (default: output)')
    ap.add_argument('--no-report', action='store_true', help='skip PDF report generation')
    ap.add_argument('--entity', default='', help='taxpayer name printed on the report cover')
    ap.add_argument('--rut', default='', help='taxpayer ID printed on the report cover')
    ap.add_argument('--period', default='', help='period covered, free text for the report')
    ap.add_argument('--offline', action='store_true',
                    help='do not contact the SII; use the cache and the embedded table only')
    ap.add_argument('--refresh-dolar', action='store_true',
                    help='ignore the cache and re-download every year from the SII')
    args = ap.parse_args()
    try:
        run(args.input, args.output, offline=args.offline, refresh_dolar=args.refresh_dolar)
    except FileNotFoundError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
    except DolarUnavailable as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(2)

    if not args.no_report:
        out = Path(args.output)
        try:
            from .report import build_all
            paths = build_all(out, args.entity, args.rut, args.period)
            print('\nReports written:')
            for pth in paths:
                print(f'  {pth}')
        except ImportError:
            print('\nreportlab not installed: skipping PDF report. '
                  'Install it with: pip install reportlab', file=sys.stderr)


if __name__ == '__main__':
    main()
