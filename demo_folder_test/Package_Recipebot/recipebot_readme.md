# RecipeBot — README

## What is this?
RecipeBot is a small NLP utility that parses unstructured recipe text
into structured JSON data (ingredients with quantities/units, ordered steps,
cooking time, servings count).

## Use Cases
- Importing recipes from plain-text cookbooks into a meal planning app
- Nutritional analysis pipelines that need structured ingredient data
- Auto-generating shopping lists from recipe URLs

## Files
- `recipe_parser.js` — Core parsing logic (ingredient + step extraction)
- `recipe_api.js` — Express API wrapper (POST /parse)
- `recipes_test_data.json` — 20 test recipes in various formats

## API
POST /parse
Body: { "text": "<raw recipe text>" }
Returns: { "ingredients": [...], "steps": [...], "metadata": {...} }

## Running Locally
npm install
node recipe_api.js
# Server starts on http://localhost:3456

## Test
curl -X POST http://localhost:3456/parse \
  -H "Content-Type: application/json" \
  -d '{"text": "1 cup flour\n2 eggs\n...\n1. Mix flour and eggs..."}'
