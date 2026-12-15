def load_stock(path):
    stock = {}
    with open(path) as handle:
        for line in handle:
            name, count = line.strip().split(",")
            stock[name] = int(count)
    return stock


def low_items(stock, limit):
    return [name for name, count in stock.items() if count < limit]


def total_items(stock):
    total = 0
    for name in stock:
        total = total + stock[name]
    return total
