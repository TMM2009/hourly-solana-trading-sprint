import json
import sys


def run():
    hello = None
    history = {}
    age = {}

    for raw in sys.stdin:
        message = json.loads(raw)
        if message['type'] == 'hello':
            hello = message
            history = {item['symbol']: [] for item in hello['symbols']}
            continue
        if message['type'] != 'batch':
            continue

        seq = message['seq']
        closes = {}
        for bar in message['bars']:
            symbol = bar['symbol']
            close = int(bar['c'])
            closes[symbol] = close
            history[symbol].append(close)

        scale = 10 ** hello['capital']['quote_scale']
        specs = {item['symbol']: item for item in hello['symbols']}
        account = message['account']
        positions = {item['symbol']: item for item in account['positions']}
        for symbol in list(age):
            if symbol not in positions:
                del age[symbol]

        orders = []
        for symbol, position in positions.items():
            close = closes.get(symbol)
            if close is None:
                continue
            age[symbol] = age.get(symbol, -1) + 1
            spec = specs[symbol]
            value = int(position['qty']) * close * scale // (10 ** (spec['qty_scale'] + spec['price_scale']))
            cost = max(1, int(position['cost_quote_units']))
            drawdown = value / cost - 1
            if age[symbol] >= 6 or drawdown <= -0.03:
                orders.append({
                    'side': 'sell', 'client_id': f'x{seq}-{symbol}', 'symbol': symbol,
                    'qty': str(position['qty']), 'max_slippage_bps': 1800,
                })

        caps = hello['caps']
        if len(orders) < caps['max_orders_per_bar'] and seq >= max(60, hello.get('warmup_bars', 0)):
            candidates = []
            for symbol, prices in history.items():
                if symbol in positions or len(prices) < 54:
                    continue
                current = prices[-1] / prices[-7] - 1
                trailing = [prices[i] / prices[i - 6] - 1 for i in range(len(prices) - 48, len(prices) - 6)]
                if len(trailing) < 24:
                    continue
                ordered = sorted(trailing)
                cutoff = ordered[max(0, len(ordered) // 10 - 1)]
                if current <= cutoff and current <= -0.012:
                    candidates.append((current, symbol))

            candidates.sort()
            open_room = max(0, min(3 - len(positions), caps['max_open_positions'] - len(positions)))
            order_room = max(0, caps['max_orders_per_bar'] - len(orders))
            candidates = candidates[:min(open_room, order_room)]
            cash = int(account['cash_quote_units'])
            equity = int(account['equity_quote_units'])
            per_order = min(equity * 2500 // 10000, cash // max(1, len(candidates)))
            minimum = int(hello['fees']['min_notional_quote_units'])
            if per_order >= minimum:
                for _, symbol in candidates:
                    orders.append({
                        'side': 'buy', 'client_id': f'b{seq}-{symbol}', 'symbol': symbol,
                        'notional_quote_units': str(per_order), 'max_slippage_bps': 1800,
                    })

        print(json.dumps({'type': 'reply', 'seq': seq, 'orders': orders}, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    run()
