def compute_payable_amount(order):
    """
    Computes total payable amount using multiple independent components.
    """
    base = calculate_base_amount(order)
    shipping = compute_shipping(order, base)

    total = base + shipping

    return apply_pricing_rules(order, total)


# ------------------ BASE CALCULATIONS ------------------


def calculate_base_amount(order):
    """
    Computes total item cost.
    """
    return sum(
        item["price"] * item.get("quantity", 1) for item in order.get("items", [])
    )


def compute_shipping(order, base_amount):
    """
    Determines shipping cost based on user and order value.
    """
    user = order.get("user", {})

    if user.get("is_premium"):
        return 0
    if base_amount > 1000:
        return 0
    if user.get("loyalty_points", 0) > 500:
        return 10
    return 40


def compute_tax(order, base_amount):
    """
    Computes tax based on region.
    """
    region = order.get("region", "default")

    if region == "IN":
        rate = 0.18
    elif region == "EU":
        rate = 0.20
    elif region == "US":
        rate = 0.07
    else:
        rate = 0.12

    tax = base_amount * rate

    if order.get("priority_delivery"):
        tax += 25  # surcharge

    return tax


# ------------------ PRICING RULES ------------------


def apply_pricing_rules(order, amount):
    """
    Applies multiple independent pricing rules.
    """
    amount = apply_coupon_discount(order, amount)
    amount = apply_seasonal_discount(order, amount)
    amount = apply_bulk_discount(order, amount)

    return finalize_amount(order, amount)


def apply_coupon_discount(order, amount):
    """
    Applies coupon-based discounts.
    """
    coupon = order.get("coupon")

    if coupon == "SAVE10":
        return amount * 0.9
    if coupon == "FLAT100" and amount > 500:
        return amount - 100
    if coupon == "FREESHIP":
        return amount - 40

    return amount


def apply_seasonal_discount(order, amount):
    """
    Applies seasonal discounts.
    """
    if order.get("season") == "festival":
        return amount * 0.95
    return amount


def apply_bulk_discount(order, amount):
    """
    Applies bulk purchase discounts.
    """
    total_items = sum(item.get("quantity", 1) for item in order.get("items", []))

    if total_items >= 20:
        return amount * 0.9
    if total_items >= 10:
        return amount * 0.95

    return amount


# ------------------ FINALIZATION ------------------


def finalize_amount(order, amount):
    amount = enforce_minimum_charge(amount)
    return adjust_for_currency(order, amount)


def enforce_minimum_charge(amount):
    if amount < 0:
        return 0
    if amount < 10:
        return 10
    return amount


def adjust_for_currency(order, amount):
    currency = order.get("currency", "INR")

    if currency == "JPY":
        return int(amount)
    if currency == "USD":
        return round(amount, 2)

    # INR and similar currencies
    return round_to_integer(amount)


def round_to_integer(value):
    return round(value)


def main():
    order = {
        "items": [
            {"price": 3.0, "quantity": 2},
            {"price": 1.5, "quantity": 3},
        ],
        "region": "IN",
        "currency": "INR",
        "user": {"is_premium": False, "loyalty_points": 100},
        "coupon": None,
        "season": None,
        "priority_delivery": False,
    }

    checkout = compute_payable_amount(order)
    print(checkout)
