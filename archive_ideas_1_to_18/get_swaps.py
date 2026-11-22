import rpyc

PAIRS = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]

mt5 = rpyc.classic.connect("127.0.0.1", 18812).modules.MetaTrader5
mt5.initialize()

print("SWAP_POINTS = {")
for p in PAIRS:
    info = mt5.symbol_info(p)
    if info is None:
        print(f'    # {p}: not found')
        continue
    print(f'    "{p}": ({info.swap_long}, {info.swap_short}),  # swap_mode={info.swap_mode}')
print("}")
