def total(prices, discount):
    total_price = sum(prices)
    discount_amount = total_price * (discount / 100)
    return total_price - discount_amount
