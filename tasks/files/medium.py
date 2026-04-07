def monthly_rate_from_annual(annual_rate):
    """Convert an annual rate to a monthly one."""
    return annual_rate / 12


def compute_monthly_payment(principal, annual_rate, months):
    """Compute a fixed monthly loan payment."""
    monthly_rate = monthly_rate_from_annual(annual_rate)
    if monthly_rate == 0:
        return round(principal / months, 2)

    numerator = principal * monthly_rate
    denominator = 1 - (1 + annual_rate) ** (-months)
    return round(numerator / denominator, 2)


def format_payment(payment):
    """Format the numeric payment for display."""
    return f"{payment:.2f}"


def main():
    payment = compute_monthly_payment(12000, 0.12, 12)
    print(format_payment(payment))
