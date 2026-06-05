stock_price = 423.74
shares = 250
broker_fee_percent = 1.5
base_cost = shares * stock_price
broker_fee = base_cost * (broker_fee_percent / 100)
total_cost = base_cost + broker_fee
print(f"Stock Price: ${stock_price:.2f}")
print(f"Shares: {shares}")
print(f"Base Cost: ${base_cost:.2f}")
print(f"Broker Fee ({broker_fee_percent}%): ${broker_fee:.2f}")
print(f"Total Cost: ${total_cost:.2f}")