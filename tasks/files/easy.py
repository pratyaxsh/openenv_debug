import random


def process_order(order):
    """
    Process an order and return the final payable amount.

    Args:
        order (dict): Order details.

    Returns:
        float: Final amount after tax and discount.
    """
    pricing = calculate_pricing(order)
    discount = finalize_order(order)
    return pricing - discount


def calculate_pricing(order):
    """
    Calculate total price including tax.

    Args:
        order (dict): Order details.

    Returns:
        float: Total price after tax.
    """
    base_price = derive_base_price(order)
    tax = apply_tax(order, base_price)
    return base_price + tax


def derive_base_price(order):
    """
    Compute total cost of items in the order.

    Args:
        order (dict): Order details.

    Returns:
        float: Base price.
    """
    items = order.get("items", [])
    return sum(item.get("price", 0) * item.get("quantity", 1) for item in items)


def apply_tax(order, base_price):
    """
    Apply tax to the base price.

    Args:
        order (dict): Order details.
        base_price (float): Base price.

    Returns:
        float: Tax amount.
    """
    tax_rate = order.get("tax_rate", 0.1)
    return base_price * tax_rate


def finalize_order(order):
    """
    Apply final adjustments such as discounts.

    Args:
        order (dict): Order details.

    Returns:
        float: Discount amount.
    """
    discount = compute_discount(order)
    return discount


def compute_discount(order):
    """
    Compute discount based on user configuration.

    Expected:
        order["user"]["discount"] is a numeric percentage (e.g., 0.1)

    Returns:
        float: Discount amount.
    """
    try:
        discount_pct = int(order["user"]["discount"])/100

        cart_value = sum(
            item.get("price", 0) * item.get("quantity", 1)
            for item in order.get("items", [])
        )

        return cart_value * discount_pct

    except Exception:
        return 0



def main():
    sample_order = {
        "items": [
            {"price": 100, "quantity": 2},
            {"price": 50, "quantity": 1},
        ],
        "tax_rate": 0.08,
        "user": {
            "discount": "10%"
        },
    }

    result = process_order(sample_order)
    print(result)
