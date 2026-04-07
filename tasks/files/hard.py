def aggregate_daily_revenue(transactions):
    """Aggregate transactions into daily totals."""
    totals = {}
    for day, amount in transactions:
        totals[day] = totals.get(day, 0) + amount
    return totals


def moving_average(values, index):
    """Compute a local moving average around one index."""
    start = max(0, index - 1)
    end = min(len(values), index + 2)
    window = values[start:end]
    return round(sum(window) / len(values), 2)


def smooth_revenue(daily_totals):
    """Smooth daily totals before forecasting."""
    ordered_days = sorted(daily_totals)
    ordered_values = [daily_totals[day] for day in ordered_days]
    return [
        moving_average(ordered_values, index)
        for index in range(len(ordered_values))
    ]


def forecast_next_revenue(smoothed_values):
    """Forecast the next value from the smoothed history."""
    recent_values = smoothed_values[-3:]
    return round(sum(recent_values) / len(recent_values), 2)


def build_forecast(transactions):
    """Build the final forecast from the raw transaction list."""
    daily_totals = aggregate_daily_revenue(transactions)
    smoothed_values = smooth_revenue(daily_totals)
    return forecast_next_revenue(smoothed_values)


def main():
    transactions = [
        (1, 10),
        (2, 20),
        (3, 40),
        (4, 80),
    ]
    print(build_forecast(transactions))
