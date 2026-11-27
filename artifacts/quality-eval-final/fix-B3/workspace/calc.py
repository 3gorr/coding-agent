def total(prices, discount):
    total_price = sum(prices)
    discounted_price = total_price * (1 - discount / 100)
    return discounted_price
