import json

user_symbols = [
    "BAJAJ-AUTO-EQ", "COALINDIA-EQ", "BSE-EQ", "RAIDEEPIND", "TASHIND", 
    "SHRENTI", "SIMANDHAR", "KRISHNA", "JAIHINDS", "GLEAM", "SOFTBPO", 
    "BRIPORT", "FRONTFN", "NETPIX", "SHASHANK", "AARCON", "GHUSHINE", 
    "GOLDLEG", "TEJASNET-EQ", "GAIL-EQ"
]

log_symbols = set()
with open('Journal.log', 'r', encoding='utf-8') as f:
    for line in f:
        try:
            data = json.loads(line)
            symbol = data.get('TradingSymbol')
            if symbol:
                log_symbols.add(symbol)
        except json.JSONDecodeError:
            continue

print("Verification Result:")
for s in user_symbols:
    status = "EXISTS" if s in log_symbols else "NOT FOUND"
    print(f"{s}: {status}")

# Also find some symbols that ARE in the log but not in user's list if many are missing
if len([s for s in user_symbols if s in log_symbols]) < len(user_symbols) / 2:
    print("\nSample symbols actually in Journal.log:")
    sample = sorted(list(log_symbols))[:20]
    for s in sample:
        print(s)
