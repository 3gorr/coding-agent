def total(prices, discount):
    total = sum(prices)
    return total * (1 - discount / 100)
