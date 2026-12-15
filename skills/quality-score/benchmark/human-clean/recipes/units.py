"""Turning an amount into the text a cook reads off a measuring spoon."""
from fractions import Fraction

# Measuring spoons come in halves, thirds and quarters; a finer fraction cannot be measured anyway.
LARGEST_DENOMINATOR = 4


def format_quantity(amount):
    """Mixed-number text of `amount` rounded to the nearest measurable fraction: 2.5 gives '2 1/2', 0.34 gives '1/3'."""
    nearest = Fraction(amount).limit_denominator(LARGEST_DENOMINATOR)
    whole, remainder = divmod(nearest.numerator, nearest.denominator)
    if remainder == 0:
        return str(whole)
    fraction = "%d/%d" % (remainder, nearest.denominator)
    return fraction if whole == 0 else "%d %s" % (whole, fraction)
