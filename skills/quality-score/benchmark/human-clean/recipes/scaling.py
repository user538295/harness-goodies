"""The recipe types and the one operation on them: scaling to another number of servings."""
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class Ingredient:
    name: str
    amount: float
    unit: str


@dataclass(frozen=True)
class Recipe:
    title: str
    servings: int
    ingredients: Tuple[Ingredient, ...]


def scale_recipe(recipe, servings):
    """The recipe rewritten for `servings`; the original is never changed.

    A recipe for zero servings could not be scaled back up, so fewer than one serving is refused."""
    if servings < 1:
        raise ValueError("a recipe needs at least one serving, got %d" % servings)
    factor = servings / recipe.servings
    scaled = tuple(Ingredient(item.name, item.amount * factor, item.unit) for item in recipe.ingredients)
    return Recipe(recipe.title, servings, scaled)
