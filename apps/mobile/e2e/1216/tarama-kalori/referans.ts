/**
 * QA 1216 tarama-kalori — the reference side of every scan check: what the app's OWN data (packages/core) says a dish /
 * food is, so the number on screen is compared with something computed before, not read off the screen.
 *
 *   npx tsx apps/mobile/e2e/1216/tarama-kalori/referans.ts dish "mercimek çorbası"      # library dish: kcal / 100 g, 1 porsiyon
 *   npx tsx apps/mobile/e2e/1216/tarama-kalori/referans.ts food "portakal suyu" [gram]   # food: kcal + C/P/F per 100 g (and at gram)
 *   npx tsx apps/mobile/e2e/1216/tarama-kalori/referans.ts scale 412 1.5                 # portion ladder: value × k
 */
import { compute, dishToRecipe, getFood, searchDishes, searchFoods } from '../../../../../packages/core/src/index';

const [cmd, q, extra] = process.argv.slice(2);
const r1 = (n: number | null | undefined) => (n == null ? null : Math.round(n * 10) / 10);

if (cmd === 'dish') {
  const hits = searchDishes(q!, { limit: 5 } as never) as unknown as { id: string; name?: string; name_tr?: string }[];
  for (const d of hits.slice(0, 5)) {
    const recipe = dishToRecipe(d as never, 1) as never as { items: { grams: number }[] };
    const res = compute(recipe as never);
    const grams = recipe.items.reduce((a, it) => a + (it.grams ?? 0), 0);
    const t = res.total;
    // the result screen shows a library dish in cooked grams (yieldGrams per serving) when the library has them
    const dd = d as unknown as { yieldGrams: number | null; servings: number };
    const served = dd.yieldGrams ? dd.yieldGrams / dd.servings : grams;
    console.log(JSON.stringify({
      id: d.id, name: d.name_tr ?? d.name, recipeGrams: r1(grams), servedGrams: r1(served), kcal: r1(t.energy_kcal),
      kcalPer100Served: r1((t.energy_kcal / Math.max(1, served)) * 100),
      carb: r1(t.carbohydrate_g), protein: r1(t.protein_g), fat: r1(t.fat_g),
    }));
  }
} else if (cmd === 'food') {
  const g = extra ? Number(extra) : 100;
  const hits = searchFoods(q!, { limit: 5 } as never) as unknown as { food?: { id: string }; id?: string }[];
  for (const h of hits.slice(0, 5)) {
    const id = h.food?.id ?? h.id;
    const f = id ? getFood(id) : undefined;
    if (!f) continue;
    const n = (f as unknown as { per100g: Record<string, number | null> }).per100g ?? (f as unknown as Record<string, number | null>);
    const k = g / 100;
    console.log(JSON.stringify({
      id, name: (f as unknown as { name_tr?: string; name?: string }).name_tr ?? (f as unknown as { name?: string }).name, grams: g,
      kcal: r1((n.energy_kcal ?? 0) * k), carb: r1((n.carbohydrate_g ?? 0) * k), protein: r1((n.protein_g ?? 0) * k), fat: r1((n.fat_g ?? 0) * k),
    }));
  }
} else if (cmd === 'scale') {
  console.log(r1(Number(q) * Number(extra)));
} else {
  console.error('dish <ad> | food <ad> [gram] | scale <değer> <kat>');
  process.exit(2);
}
