// RecipeBot — NLP Recipe Parser
// Project: Kitchen AI assistant for structured recipe extraction
// Extracts ingredients, steps, and metadata from unstructured text recipes

const UNITS = [
  'cup', 'cups', 'tbsp', 'tsp', 'tablespoon', 'teaspoon',
  'oz', 'ounce', 'ounces', 'lb', 'lbs', 'pound', 'pounds',
  'g', 'gram', 'grams', 'kg', 'ml', 'liter', 'liters',
  'pinch', 'dash', 'handful', 'clove', 'cloves', 'slice', 'slices',
];

const FRACTION_MAP = {
  '½': 0.5, '¼': 0.25, '¾': 0.75, '⅓': 0.333, '⅔': 0.667,
};

/**
 * Parse a raw ingredient string like "2½ cups all-purpose flour, sifted"
 * Returns { quantity, unit, ingredient, notes }
 */
function parseIngredient(line) {
  line = line.trim().replace(/^[-•*]\s*/, '');

  let quantity = null;
  let unit = null;

  // Replace unicode fractions
  for (const [frac, val] of Object.entries(FRACTION_MAP)) {
    line = line.replace(frac, ` ${val}`);
  }

  // Match leading number / fraction
  const numMatch = line.match(/^(\d+(?:\.\d+)?(?:\s+\d+\/\d+)?)\s*/);
  if (numMatch) {
    quantity = parseFloat(numMatch[1]);
    line = line.slice(numMatch[0].length);
  }

  // Match unit
  const unitPattern = new RegExp(`^(${UNITS.join('|')})s?\\b\\s*`, 'i');
  const unitMatch = line.match(unitPattern);
  if (unitMatch) {
    unit = unitMatch[1].toLowerCase();
    line = line.slice(unitMatch[0].length);
  }

  // Split ingredient from notes (comma-separated)
  const [ingredient, ...noteParts] = line.split(',');

  return {
    quantity,
    unit,
    ingredient: ingredient.trim(),
    notes: noteParts.join(',').trim() || null,
  };
}

/**
 * Extract steps from recipe text, splitting on numbered lists or newlines.
 */
function extractSteps(text) {
  const lines = text.split('\n').map(l => l.trim()).filter(Boolean);
  const steps = [];

  for (const line of lines) {
    // Skip headings
    if (/^#+\s/.test(line) || /^(ingredients?|instructions?|method|directions?):?$/i.test(line)) continue;
    // Numbered step
    const numbered = line.match(/^\d+[.)]\s+(.+)/);
    if (numbered) { steps.push(numbered[1]); continue; }
    // Long enough to be a step
    if (line.length > 20 && !/^[-•]/.test(line)) steps.push(line);
  }
  return steps;
}

module.exports = { parseIngredient, extractSteps };
