# recipes

Scale a recipe to a different number of servings and print the shopping list with quantities a cook can measure.

## Use

```python
from recipes import Ingredient, Recipe, scale_recipe, shopping_list

pancakes = Recipe("Pancakes", 4, (Ingredient("flour", 200, "g"), Ingredient("milk", 0.5, "l")))
print("\n".join(shopping_list(scale_recipe(pancakes, 6))))
```

## Test

```
python -m unittest discover tests
```

The tests need nothing but the standard library (Python 3.9 or later).

## Layout

- `recipes/scaling.py`: the `Recipe` and `Ingredient` types and `scale_recipe`.
- `recipes/units.py`: `format_quantity`, which rounds an amount to halves, thirds and quarters.
- `recipes/shopping.py`: `shopping_list`, one printable line per ingredient.
