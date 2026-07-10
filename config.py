CLASS_NAMES = ['headline--4', 'meal-title', 'product-name', 'vegan-icon', 'halal-icon', 'sustainable-icon']

# Blacklist entries: (item name, meal or None).
# meal=None means the item is blacklisted for every meal it shows up in.
# meal="breakfast"/"lunch"/"dinner" scopes the block to that meal only --
# this matters because weekends serve breakfast-style items (sausage, eggs,
# pancakes...) during the lunch slot, and those shouldn't be filtered out
# of "pro" then even though they'd be filtered on a normal weekday breakfast.
BLACKLIST: list[tuple[str, str | None]] = [
    # always blacklisted, regardless of meal
    ("General Tso Tofu", None),
    ("Sweet Thai Chili Sauce", None),
    ("Assorted Sauces", None),
    ("Garlic cheese bread pizza", None),
    ("Pepperoni pizza", None),
    ("Seafood pasta", None),
    ("Spaghetti and meatballs", None),
    ("MAC N' CHEESE", None),
    ("Garlic bread", None),
    ("Tartar Sauce", None),
    ("Beef ravioli", None),
    ("Cheese cannelloni", None),
    ("Caesar Salad", None),
    ("Italian Pasta Salad", None),
    ("Cornbread", None),
    ("Mashed potatoes", None),
    ("Ham", None),
    ("PIZZA DAY", None),
    ("Chicken pesto pizza", None),
    ("whole wheat penne in pesto sauce", None),
    ("Vegetarian pizza", None),
    ("Spaghetti and homemade meatballs", None),
    ("Butter chicken", None),
    ("Vegetarian samosas", None),
    ("Braised curried cabbage", None),
    ("Fresh fennel and tomato broth and mussels", None),
    ("Green Thai Curry Sauce and Mussels", None),
    ("potato puffs", None),
    ("Horseradish", None),
    ("Naan bread, vegetable samosas", None),

    # breakfast-only: these show up during the lunch slot on weekend
    # brunch days and should be allowed to survive filtering there.
    ("Bacon", "breakfast"),
    ("MADE TO ORDER OMELETTES", "breakfast"),
    ("Bacon, egg, lettuce and tomato on bagel", "breakfast"),
    ("Eggs made-to-order", "breakfast"),
    ("Sausage patty", "breakfast"),
    ("Scrambled eggs", "breakfast"),
    ("Belgian waffles", "breakfast"),
    ("Turkey cranberry sausages", "breakfast"),
    ("CREPE BAR", "breakfast"),
    ("Blueberry pancakes", "breakfast"),
    ("Eggs Benedict (ham)", "breakfast"),
    ("Eggs Benedict (spinach)", "breakfast"),
    ("Eggs made-to-order and scrambled eggs", "breakfast"),
    ("Turkey Sausage", "breakfast"),
    ("uOttawa Griddle (French toast sandwich with egg and cheese)", "breakfast"),
    ("PANCAKE BAR", "breakfast"),
    ("Sausage Egg and Cheese on English Muffin", "breakfast"),
    ("Turkey breakfast sausage", "breakfast"),
    ("Breakfast Ham", "breakfast"),
]

# Kept for backward compatibility with anything still importing the old
# flat-string name.
blacklist = BLACKLIST
