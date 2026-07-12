# Fridge2Recipe Dual-Model Demo Result

## 1. Image Recognition Comparison

| Model | Ingredients used for recipe recommendation |
|---|---|
| Base Qwen3-VL-8B | bell pepper, cheese, corn, mushroom, sausage, tomato |
| Fine-tuned Fridge2Recipe-Qwen3VL-8B | bell pepper, cheese, corn, mushroom, onion, tomato |

## 2. Difference

- Shared ingredients: bell pepper, cheese, corn, mushroom, tomato
- Only in base model: sausage
- Only in fine-tuned model: onion

## 3. Base Model Recipe Recommendation

Detected photo ingredients: cheese, corn, mushroom, sausage, tomato
Mode: dual-output
Section A: Strict best matches use only detected photo ingredients plus common seasonings/aromatics.
Section B: Recommended matches may additionally assume room-temperature staples such as rice, noodles, pasta, flour and bread.

================================================================================
A. Strict Best Matches
================================================================================
Recommendation 1: Corn and Jalapeño Chili Flatbread
Score: 0.748
Matched photo ingredients: cheese, corn
Ignored seasonings/aromatics: oil, pepper, salt
Original ingredients text:
['1 (14-ounce) can creamed corn', '4 1/2 ounces grated haloumi', '4 1/2 ounces grated mozzarella', '1 tablespoon chopped pickled jalapeño peppers', '1 tablespoon finely grated lime zest', 'Sea salt and cracked black pepper', 'Cracked black pepper', '4–6 small pita breads, halved', 'Extra-virgin olive oil, for brushing']
Steps:
1. Preheat a grill pan or grill over high heat.
2. Place the creamed corn, haloumi, mozzarella, jalapeños, lime zest, salt and pepper in a bowl and mix to combine.
3. Spoon the mixture into the pita halves and press to fill to the edges.
4. Brush the pitas with the oil and grill for 2–3 minutes on each side or until lightly charred and the cheese has melted.
5. Cut into wedges to serve.

Recommendation 2: The Duckor Deluxe Wood-Fired Pizza
Score: 0.694
Matched photo ingredients: cheese, mushroom, tomato
Ignored seasonings/aromatics: pepper, salt
Original ingredients text:
['1 (28-ounce) can whole peeled tomatoes (preferably San Marzano)', 'Cornmeal (for dusting)', '1 pound pizza dough, divided into 2 even balls', 'Kosher salt, freshly ground black pepper', '8 ounces fresh mozzarella, torn into bite-sized pieces, divided', '4 medium crimini or button mushrooms (about 2 ounces), thinly sliced, divided', '2 ounces thinly sliced cured meats, such as pepperoni, soppressata, and/or salami, divided', '1 shallot, thinly sliced into rings, divided', 'Honey, crushed red pepper flakes, and basil leaves (for serving)', 'A pizza-oven attachment for a charcoal grill, such as a KettlePizza; 2 medium-sized firewood logs; a pizza stone; a pizza peel']
Steps:
1. Prepare a charcoal grill for high heat, stacking lit coals in the rear of the grill.
2. Add logs to charcoal.
3. Place pizza-oven attachment on grill; place pizza stone on grate.
4. Let grill reach 800°F, about 5 minutes.
5. Meanwhile, drain tomatoes in a colander.
6. Crush into small pieces with your hands, drain again, and transfer to a medium bowl.
7. Lightly dust pizza peel with cornmeal.
8. Working with 1 piece at a time, stretch dough, letting it hang off your fingertips and rotating quickly around the edge, until dough is about 10" in diameter (it doesn't need to be a perfect circle).

Recommendation 3: Lamb, Goat Cheese, and Heirloom Tomato Salad
Score: 0.688
Matched photo ingredients: cheese, tomato
Original ingredients text:
['8 heirloom tomatoes (960g), sliced', '1/2 x quantity shredded Slow-Roasted Lamb Shoulder', '300g (10 1/2 oz) goat cheese, crumbled', 'Seeds from 1 pomegranate', '1 long green chile, sliced', '1/2 x quantity Salsa Verde', 'Baby (micro) basil, to serve']
Steps:
1. Divide the tomato, lamb, goat cheese, pomegranate, and chile between serving plates.
2. Drizzle with the salsa verde and sprinkle with basil to serve.

Recommendation 4: Grilled Corn with Hot Paprika Oil and Manchego Cheese (Maíz Rustido)
Score: 0.6808
Matched photo ingredients: cheese, corn
Ignored seasonings/aromatics: oil, salt
Original ingredients text:
['1 lime', '3 ears of corn, husks and silk removed', '1 teaspoon hot pimentón (smoked paprika)', '4 teaspoons extra-virgin olive oil', '1 ounce aged Manchego cheese', 'Maldon sea salt']
Steps:
1. Heat a grill to high. (As an alternative, you could use a rack set over a gas burner.).
2. Trim the top and bottom off the lime.
3. Remove and reserve the zest.
4. Slice between the membranes to release the lime segments.
5. Reserve in a large bowl.
6. Grill the corn, turning to char evenly, until dark brown all over and tender, about 5 minutes.
7. When cool enough to handle, cut the kernels off the cobs.
8. Transfer to the bowl containing the lime segments and toss until well mixed.

Recommendation 5: Mushroom Quesadillas
Score: 0.6784
Matched photo ingredients: cheese, mushroom
Original ingredients text:
['2 tortillas', '1/2 cup grated cheese, such as monterey jack or cheddar', '1/2 cup sliced mushrooms']
Steps:
1. Heat a skillet over medium-high heat.
2. Place the tortilla in the pan and cook for about 1 minute, until it begins to bubble.
3. Flip the tortilla over and sprinkle cheese all over the top.
4. Once the cheese begins to melt, top half of the tortilla with mushrooms, and fold in half.
5. Cook for 2 minutes on each side, until the cheese is melted and everything is hot.
6. Remove the quesadilla from the heat, open, and add your choice of stuffings.

================================================================================
B. Recommended Matches With Room-Temperature Pantry Staples
================================================================================
Recommendation 1: Pasta Salad with Tomatoes and Corn
Score: 0.7824
Matched photo ingredients: cheese, corn, tomato
Assumed room-temperature staples: pasta
Ignored seasonings/aromatics: garlic, oil
Original ingredients text:
['5 tablespoons olive oil', '5 tablespoons red wine vinegar', '1/2 cup chopped fresh basil', '2 large garlic cloves, chopped', '1 1/2 cups fresh corn kernels (cut from 3 ears) or frozen, thawed', '1 1/4 pounds plum tomatoes, chopped', '8 ounces penne pasta, freshly cooked', '1/2 cup grated Parmesan cheese']
Steps:
1. Whisk 4 tablespoons oil, vinegar, basil and garlic in large bowl to blend.
2. Heat remaining 1 tablespoon oil in heavy large skillet over medium heat.
3. Add corn; sauté 3 minutes.
4. Add corn to dressing in bowl.
5. Add tomatoes, pasta and cheese to bowl and toss to blend.
6. Season salad with salt and pepper.

Recommendation 2: Grandma-Style Pizza
Score: 0.6784
Matched photo ingredients: cheese, tomato
Ignored seasonings/aromatics: garlic, oil, pepper, salt
Original ingredients text:
['One 28-oz. can whole peeled tomatoes', '2 anchovies', '2 garlic cloves', '6 tablespoons olive oil', '1/4 cup basil leaves', 'Salt', 'Pepper', '12 ounces fresh mozzarella, grated', 'Grandma-Style Pizza Dough']
Steps:
1. Drain one 28-oz. can whole peeled tomatoes and pulse tomatoes with 2 anchovies, 2 garlic cloves, 6 tablespoons olive oil, and 1/4 cup basil leaves in a food processor or blender until mostly smooth (some texture is okay); season with salt and pepper.
2. A classic Grandma-just sauce and mozzarella-flips the usual script: Add cheese before sauce.
3. Master this basic pie and you're ready to improvise (see below for ideas).
4. Place a rack in lower third of oven and preheat to 525° or as high as oven will go.
5. Once Grandma-Style Pizza Dough has risen on baking sheet, top with 12 ounces fresh mozzarella, grated, and dot pie with 1 1/2 cups Fresh Tomato Pizza Sauce.
6. Bake pie until golden brown and crisp on bottom and sides, 20-30 minutes.

Recommendation 3: Grilled Mushroom  Antipasto Salad
Score: 0.6688
Matched photo ingredients: cheese, mushroom
Ignored seasonings/aromatics: garlic, oil, pepper, salt
Original ingredients text:
['2 lb. assorted mushrooms (such as crimini, shiitake, and/or maitake), wiped clean, trimmed, torn into big pieces if large', '7 Tbsp. extra-virgin olive oil, divided', 'Kosher salt', '2 Tbsp. Champagne vinegar or white wine vinegar', '1 tsp. Aleppo-style pepper', '1 tsp. dried oregano', '1 garlic clove, finely grated', 'Freshly ground black pepper', '2 oz. Parmesan, shaved', '½ cup Castelvetrano olives, coarsely chopped', '¼ cup drained Peppadew peppers in brine, coarsely chopped']
Steps:
1. Prepare a grill for high heat.
2. Toss mushrooms and 3 Tbsp. oil in a large bowl to coat.
3. Grill, turning occasionally with tongs, until lightly charred, 2–6 minutes (depending on size and type).
4. Return to bowl; season with salt.
5. Whisk vinegar, Aleppo-style pepper, oregano, garlic, and remaining 4 Tbsp. oil in a small bowl to combine; season vinaigrette with salt and black pepper.
6. Pour over mushrooms and toss to coat.
7. Add Parmesan, olives, and Peppadew peppers; gently toss to combine.

Recommendation 4: Ultimate Caprese Salad
Score: 0.6655
Matched photo ingredients: cheese, tomato
Assumed room-temperature staples: bread
Ignored seasonings/aromatics: oil, pepper, salt
Original ingredients text:
['1 pint mixed cherry tomatoes, preferably heirloom, halved', '7 tablespoons (or more) extra-virgin olive oil, divided', 'Flaky sea salt', '2 pounds mixed medium and large tomatoes, preferably heirloom, cut into thin slices and/or wedges', '8 ounces buffalo mozzarella or mozzarella, room temperature, torn into pieces', 'Coarsely ground black pepper', 'Small basil leaves and toasted country bread (for serving)']
Steps:
1. Toss cherry tomatoes with 1 Tbsp. oil in a small bowl; season with salt.
2. Arrange tomato slices on a platter, slightly overlapping; season generously with salt.
3. Arrange mozzarella over tomatoes; lightly season mozzarella with salt.
4. Spoon cherry tomatoes over salad and drizzle with 6 Tbsp. oil; season with pepper.
5. Let stand 30 minutes to let flavors meld and release juices from tomatoes and mozzarella.
6. Top salad with basil and additional salt and oil, if desired.
7. Serve with bread alongside.

Recommendation 5: French Bread Pizzas with Mozzarella and Pepperoni
Score: 0.6655
Matched photo ingredients: cheese, tomato
Assumed room-temperature staples: bread
Ignored seasonings/aromatics: garlic, pepper
Original ingredients text:
['1 (12–14") soft loaf French or Italian bread, split in half lengthwise', '1 garlic clove, smashed', '1/2 cup store-bought tomato sauce', '1 cup coarsely grated mozzarella (about 4 ounces)', '3 ounces sliced pepperoni', '1/4 teaspoon crushed red-pepper flakes (optional)', '2 tablespoons coarsely chopped fresh basil']
Steps:
1. Position rack in top third of oven and preheat to 425°F.
2. Place bread, cut side up, on a rimmed baking sheet and bake 5 minutes.
3. Remove from oven and rub cut sides with garlic.
4. Spread tomato sauce on cut sides of bread.
5. Top with mozzarella, pepperoni, and red-pepper flakes, if using.
6. Bake until cheese is melted and golden brown, about 10 minutes.
7. Top with basil.


## 4. Fine-tuned Model Recipe Recommendation

Detected photo ingredients: cheese, corn, mushroom, onion, tomato
Mode: dual-output
Section A: Strict best matches use only detected photo ingredients plus common seasonings/aromatics.
Section B: Recommended matches may additionally assume room-temperature staples such as rice, noodles, pasta, flour and bread.

================================================================================
A. Strict Best Matches
================================================================================
Recommendation 1: Quesadillas with Oaxacan Cheese and Squash Blossoms
Score: 0.784
Matched photo ingredients: cheese, corn, onion
Ignored seasonings/aromatics: garlic, oil, salt
Original ingredients text:
['2 tablespoons olive oil', '1/2 white onion, thinly sliced', '2 garlic cloves, thinly sliced', 'Kosher salt', '4 corn tortillas', '2 ounces Oaxacan cheese or fresh mozzarella, grated (about 1/2 cup)', '8 squash blossoms, stems and stamens removed']
Steps:
1. Heat oil in a large skillet, preferably cast iron, over medium.
2. Cook onion and garlic, stirring occasionally, until very soft and golden, 10–12 minutes; season with salt.
3. Transfer to a small bowl and wipe skillet clean.
4. Toast a tortilla in the same skillet over medium-high until golden brown but not crunchy on one side, about 1 minute.
5. Turn tortilla over and scatter one-quarter of cheese over one half of toasted side.
6. Arrange 2 squash blossoms and one-quarter of onion mixture on top of cheese and fold tortilla in half to create a half-moon.
7. Press down on it lightly to help tortilla adhere.
8. Continue cooking, turning once or twice and pressing occasionally, until cheese is melted and tortilla begins to brown and crisp in spots (turn down the heat if needed), about 3 minutes.

Recommendation 2: Corn and Jalapeño Chili Flatbread
Score: 0.748
Matched photo ingredients: cheese, corn
Ignored seasonings/aromatics: oil, pepper, salt
Original ingredients text:
['1 (14-ounce) can creamed corn', '4 1/2 ounces grated haloumi', '4 1/2 ounces grated mozzarella', '1 tablespoon chopped pickled jalapeño peppers', '1 tablespoon finely grated lime zest', 'Sea salt and cracked black pepper', 'Cracked black pepper', '4–6 small pita breads, halved', 'Extra-virgin olive oil, for brushing']
Steps:
1. Preheat a grill pan or grill over high heat.
2. Place the creamed corn, haloumi, mozzarella, jalapeños, lime zest, salt and pepper in a bowl and mix to combine.
3. Spoon the mixture into the pita halves and press to fill to the edges.
4. Brush the pitas with the oil and grill for 2–3 minutes on each side or until lightly charred and the cheese has melted.
5. Cut into wedges to serve.

Recommendation 3: Roasted Broccolini with Winey Mushrooms
Score: 0.7048
Matched photo ingredients: cheese, mushroom, onion
Ignored seasonings/aromatics: oil, pepper, salt
Original ingredients text:
['1 1/2 pounds broccolini (2 large bunches), ends trimmed', '4 tablespoons olive oil (divided)', '1 teaspoon kosher salt (divided)', '1 small sweet onion, finely diced', '8 ounces cremini or other mushrooms, thinly sliced', '1/4 cup dry white wine or vermouth', '1/4 teaspoon freshly ground black pepper', 'Grated Parmesan cheese, for serving (optional)']
Steps:
1. Preheat the oven to 400°F.
2. Put the broccolini on a baking sheet, drizzle with 2 tablespoons of the oil, sprinkle with 1/2 teaspoon of the salt, and toss to coat evenly, then spread in a single layer.
3. Roast the broccolini, turning once with tongs, for 10 to 15 minutes, until crisp-tender.
4. If the broccolini stems are not uniform in size, remove thinner ones as they are done.
5. Transfer the broccolini to a platter. (The broccolini can be cooked several hours ahead of time and kept at room temperature.).
6. In a large (12 inches or wider), deep frying pan, heat the remaining 2 tablespoons oil over medium heat.
7. Add the onion and cook, stirring occasionally, for about 5 minutes, until starting to soften.
8. Raise the heat to medium-high, add the mushrooms and the remaining 1/2 teaspoon salt, and cook, stirring occasionally, for 7 to 10 minutes, until the mushrooms are golden brown. (The mushrooms will release a lot of liquid before reabsorbing it and browning.

Recommendation 4: Sunflower Seed "Risotto" with Squash and Mushrooms
Score: 0.694
Matched photo ingredients: cheese, mushroom, onion
Ignored seasonings/aromatics: garlic, oil, pepper, salt
Original ingredients text:
['4 cups raw sunflower seeds', '2/3 cup heavy cream', '2/3 cup freshly grated Parmesan (about 1 ounce), plus more for serving', '4 tablespoons olive oil, divided', '1/2 large onion, finely chopped', '4 garlic cloves, finely chopped, divided', '6 thyme sprigs, divided, plus more for serving', '2 cups vegetable broth', '2 tablespoons dry white wine', '3 cups 1/2" cubed butternut squash (about 1 pound squash)', '3 1/2 ounces shiitake or cremini mushrooms, trimmed, coarsely chopped', '1 1/2 teaspoons kosher salt, plus more', '1/2 teaspoon freshly ground black pepper, plus more']
Steps:
1. Place sunflower seeds in a medium, wide, heavy pot or Dutch oven and cover with water.
2. Cover pot and bring to a boil, then reduce to a simmer and cook until al dente, 45–55 minutes.
3. Strain seeds through a fine-mesh sieve into a large bowl, reserving cooking liquid.
4. Transfer 1 cup cooking liquid and 1 cup seeds to a blender; reserve remaining seeds and discard remaining liquid.
5. Add cream and 2/3 cup Parmesan and blend until very smooth.
6. Wipe out pot.
7. Heat 2 Tbsp. oil in pot over medium.
8. Add onion, half of garlic, and 4 thyme sprigs.

Recommendation 5: The Duckor Deluxe Wood-Fired Pizza
Score: 0.694
Matched photo ingredients: cheese, mushroom, tomato
Ignored seasonings/aromatics: pepper, salt
Original ingredients text:
['1 (28-ounce) can whole peeled tomatoes (preferably San Marzano)', 'Cornmeal (for dusting)', '1 pound pizza dough, divided into 2 even balls', 'Kosher salt, freshly ground black pepper', '8 ounces fresh mozzarella, torn into bite-sized pieces, divided', '4 medium crimini or button mushrooms (about 2 ounces), thinly sliced, divided', '2 ounces thinly sliced cured meats, such as pepperoni, soppressata, and/or salami, divided', '1 shallot, thinly sliced into rings, divided', 'Honey, crushed red pepper flakes, and basil leaves (for serving)', 'A pizza-oven attachment for a charcoal grill, such as a KettlePizza; 2 medium-sized firewood logs; a pizza stone; a pizza peel']
Steps:
1. Prepare a charcoal grill for high heat, stacking lit coals in the rear of the grill.
2. Add logs to charcoal.
3. Place pizza-oven attachment on grill; place pizza stone on grate.
4. Let grill reach 800°F, about 5 minutes.
5. Meanwhile, drain tomatoes in a colander.
6. Crush into small pieces with your hands, drain again, and transfer to a medium bowl.
7. Lightly dust pizza peel with cornmeal.
8. Working with 1 piece at a time, stretch dough, letting it hang off your fingertips and rotating quickly around the edge, until dough is about 10" in diameter (it doesn't need to be a perfect circle).

================================================================================
B. Recommended Matches With Room-Temperature Pantry Staples
================================================================================
Recommendation 1: Pasta Salad with Tomatoes and Corn
Score: 0.7824
Matched photo ingredients: cheese, corn, tomato
Assumed room-temperature staples: pasta
Ignored seasonings/aromatics: garlic, oil
Original ingredients text:
['5 tablespoons olive oil', '5 tablespoons red wine vinegar', '1/2 cup chopped fresh basil', '2 large garlic cloves, chopped', '1 1/2 cups fresh corn kernels (cut from 3 ears) or frozen, thawed', '1 1/4 pounds plum tomatoes, chopped', '8 ounces penne pasta, freshly cooked', '1/2 cup grated Parmesan cheese']
Steps:
1. Whisk 4 tablespoons oil, vinegar, basil and garlic in large bowl to blend.
2. Heat remaining 1 tablespoon oil in heavy large skillet over medium heat.
3. Add corn; sauté 3 minutes.
4. Add corn to dressing in bowl.
5. Add tomatoes, pasta and cheese to bowl and toss to blend.
6. Season salad with salt and pepper.

Recommendation 2: Walla Walla Onion, Pine Mushroom Fonduta
Score: 0.714
Matched photo ingredients: cheese, mushroom, onion
Assumed room-temperature staples: flour
Ignored seasonings/aromatics: oil, pepper, salt
Original ingredients text:
['4 Walla Walla (sweet) onions (about 1 lb each)', '1 cup coarse salt, for roasting', '½ cup extra virgin olive oil', '2 cups peeled, washed, and thinly sliced pine mushrooms', '¼ cup all-purpose flour', '2 cups Vegetable Stock', '½ cup heavy cream', 'Reserved chopped innards from onions', '2 tbsp. thyme leaves Kosher salt', 'Fresh-ground black pepper', '1 cup small torn pieces day- old Arctic Sourdough', '2 cups grated Gruyère-style cheese (we like Farm House Natural Cheeses Heidi)', '1 cup grated Gruyère-style cheese', 'Arctic Sourdough']
Steps:
1. Preheat the oven to 450°F.
2. Cut the very tops (about 1 inch) off the onions and then replace.
3. Make a bed of coarse salt in a small roasting pan.
4. Place the onions on the salt and roast for about an hour, or until soft through.
5. When cool enough to handle, scoop out the insides of the onions, leaving the outer two layers intact within the skin.
6. Take care not to scrape out the base of the onions, as the fonduta will leak out the bottom.
7. Finely chop half of the onion innards for the filling.
8. Set aside.

Recommendation 3: Sausage Meatball Sandwiches
Score: 0.694
Matched photo ingredients: cheese, onion, tomato
Ignored seasonings/aromatics: garlic, oil, pepper, salt
Original ingredients text:
['1 1/2 pounds hot and/or sweet Italian sausage, casings removed', '8 tablespoons olive oil, divided', '1 fennel bulb, core removed, thinly sliced', '1 large onion, chopped', '10 cloves garlic, thinly sliced, divided', 'Kosher salt, freshly ground pepper', '1 28-ounce can whole peeled tomatoes', '1 cup (packed) basil leaves', '4 soft hoagie rolls, split lengthwise down tops', '4 ounces fresh mozzarella, sliced']
Steps:
1. Using wet hands, lightly roll sausage into 12 golf ball–size balls (about 2 oz. each).
2. Heat 2 Tbsp. oil in a large Dutch oven or other heavy pot over medium.
3. Cook meatballs, turning occasionally, until browned all over, 10–12 minutes.
4. Transfer to a plate.
5. Add fennel, onion, half of garlic, and 2 Tbsp. oil to same pot; season with salt and pepper and cook, stirring often, until onion is translucent and golden brown around edges, 8–10 minutes.
6. Add tomatoes, crushing with your hands as you go, and bring to a simmer.
7. Season with salt and pepper and cook, stirring occasionally, until sauce just begins to thicken, 5–8 minutes.
8. Return meatballs to pot, bring to a simmer, and cook, stirring occasionally, until sauce is reduced by half and meatballs are coated and cooked through, 15–20 minutes.

Recommendation 4: Lamb, Goat Cheese, and Heirloom Tomato Salad
Score: 0.688
Matched photo ingredients: cheese, tomato
Original ingredients text:
['8 heirloom tomatoes (960g), sliced', '1/2 x quantity shredded Slow-Roasted Lamb Shoulder', '300g (10 1/2 oz) goat cheese, crumbled', 'Seeds from 1 pomegranate', '1 long green chile, sliced', '1/2 x quantity Salsa Verde', 'Baby (micro) basil, to serve']
Steps:
1. Divide the tomato, lamb, goat cheese, pomegranate, and chile between serving plates.
2. Drizzle with the salsa verde and sprinkle with basil to serve.

Recommendation 5: Grilled Corn with Hot Paprika Oil and Manchego Cheese (Maíz Rustido)
Score: 0.6808
Matched photo ingredients: cheese, corn
Ignored seasonings/aromatics: oil, salt
Original ingredients text:
['1 lime', '3 ears of corn, husks and silk removed', '1 teaspoon hot pimentón (smoked paprika)', '4 teaspoons extra-virgin olive oil', '1 ounce aged Manchego cheese', 'Maldon sea salt']
Steps:
1. Heat a grill to high. (As an alternative, you could use a rack set over a gas burner.).
2. Trim the top and bottom off the lime.
3. Remove and reserve the zest.
4. Slice between the membranes to release the lime segments.
5. Reserve in a large bowl.
6. Grill the corn, turning to char evenly, until dark brown all over and tender, about 5 minutes.
7. When cool enough to handle, cut the kernels off the cobs.
8. Transfer to the bowl containing the lime segments and toss until well mixed.
