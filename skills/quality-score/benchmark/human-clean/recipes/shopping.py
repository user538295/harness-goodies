"""The printable shopping list of a recipe."""
from recipes.units import format_quantity


def shopping_list(recipe):
    """One line per ingredient, in recipe order, such as '1 1/2 l milk'."""
    return ["%s %s %s" % (format_quantity(item.amount), item.unit, item.name) for item in recipe.ingredients]
