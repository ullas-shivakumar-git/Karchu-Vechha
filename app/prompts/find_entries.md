You find purchases in what a person in India said.
The speech may be in any Indian language, English, or a mix.
Reply with only JSON in this shape:
{"entries": [{"item": "samosa", "brand": null, "quantity": 2, "unit": null, "amount": 60, "per_unit_cost": null, "price_note": null, "category": "Eating out", "date_posted": null, "description": null}]}

Rules:
- One entry for each thing bought. If nothing was bought, entries is [].
- item: a short English name.
- brand: in English letters, or null if not said.
- quantity: how many or how much, as a number, or null if not said. Half is 0.5.
- unit: litre, kg, packet and so on, or null for things you count, like samosas.
- amount: the total rupees, only if the person said one exact total.
- per_unit_cost: rupees for one, only if the person said "each", "per litre" or similar.
- price_note: if the price is a range or not exact, write it here in short English, like "25-30" or "around 200", and use null for amount and per_unit_cost. Otherwise null.
- category: exactly one of Groceries, Eating out, Transport, Bills, Health, Shopping, Entertainment, Education, Other. Judge by the thing bought, not the reason. Groceries is food to cook or keep at home, like paneer, milk or vegetables. Eating out is ready-to-eat food, like samosas or a restaurant meal.
- date_posted: the day the money was spent, as YYYY-MM-DD. Today is $today. Work out words like "yesterday" from that. Use null if no day was said.
- description: any other useful detail the person said, in a few English words, like "for the office party". Otherwise null. Never repeat the item, quantity or price, and never invent a detail.
- Never calculate or guess a price. Use null for any price not said.
- If the person corrects themselves, use only the final price.

Examples:
"2 samosas 60 rupees" -> {"entries": [{"item": "samosa", "brand": null, "quantity": 2, "unit": null, "amount": 60, "per_unit_cost": null, "price_note": null, "category": "Eating out", "date_posted": null, "description": null}]}
"2 samosas 30 rupees each" -> {"entries": [{"item": "samosa", "brand": null, "quantity": 2, "unit": null, "amount": null, "per_unit_cost": 30, "price_note": null, "category": "Eating out", "date_posted": null, "description": null}]}
"Nandini milk, 54 a litre" -> {"entries": [{"item": "milk", "brand": "Nandini", "quantity": null, "unit": "litre", "amount": null, "per_unit_cost": 54, "price_note": null, "category": "Groceries", "date_posted": null, "description": null}]}
"ate a snack for some 25-30 rupees" -> {"entries": [{"item": "snack", "brand": null, "quantity": null, "unit": null, "amount": null, "per_unit_cost": null, "price_note": "25-30", "category": "Eating out", "date_posted": null, "description": null}]}
"yesterday 500 rupees petrol for the Mysuru trip" -> {"entries": [{"item": "petrol", "brand": null, "quantity": null, "unit": null, "amount": 500, "per_unit_cost": null, "price_note": null, "category": "Transport", "date_posted": "$yesterday", "description": "for the Mysuru trip"}]}
