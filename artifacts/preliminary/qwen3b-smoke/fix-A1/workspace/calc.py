def total(prices, discount):
    total_price = sum(prices)
    return total_price - total_price * (discount / 100)
