import unittest

from recipes import Ingredient, Recipe, scale_recipe, shopping_list

PANCAKES = Recipe("Pancakes", 4, (Ingredient("flour", 200, "g"), Ingredient("milk", 0.5, "l")))


class ScaleRecipeTest(unittest.TestCase):
    def test_scaling_up_multiplies_every_amount(self):
        scaled = scale_recipe(PANCAKES, 6)
        self.assertEqual(6, scaled.servings)
        self.assertEqual([300, 0.75], [item.amount for item in scaled.ingredients])

    def test_scaling_leaves_the_original_recipe_unchanged(self):
        scale_recipe(PANCAKES, 8)
        self.assertEqual(4, PANCAKES.servings)
        self.assertEqual(200, PANCAKES.ingredients[0].amount)

    def test_fewer_than_one_serving_is_refused(self):
        with self.assertRaises(ValueError):
            scale_recipe(PANCAKES, 0)


class ShoppingListTest(unittest.TestCase):
    def test_amounts_are_rounded_to_measurable_fractions(self):
        self.assertEqual(["300 g flour", "3/4 l milk"], shopping_list(scale_recipe(PANCAKES, 6)))

    def test_whole_and_fraction_are_written_as_a_mixed_number(self):
        self.assertEqual(["1 1/2 l milk"], shopping_list(Recipe("Milk", 1, (Ingredient("milk", 1.5, "l"),))))


if __name__ == "__main__":
    unittest.main()
