/** Example searches offered on the home page. */
const SUGGESTIONS = [
  "spiral galaxy",
  "aurora over a frozen lake",
  "comet tail",
  "Saturn's rings",
  "total solar eclipse",
  "Milky Way over mountains",
  "planetary nebula",
  "craters on the Moon",
  "Mars rover panorama",
  "colliding galaxies",
  "star-forming region",
  "meteor shower",
  "Jupiter's clouds",
  "supernova remnant",
  "International Space Station",
  "noctilucent clouds",
  "dark nebula",
  "globular star cluster",
  "lunar eclipse",
  "zodiacal light",
  "black hole",
  "rocket launch",
  "galaxy cluster",
  "sunspots",
];

/** ``count`` different suggestions in random order. */
export function pickSuggestions(count: number): string[] {
  const pool = [...SUGGESTIONS];
  // Partial Fisher–Yates shuffle: the first ``count`` slots end up uniformly random.
  for (let i = 0; i < Math.min(count, pool.length); i++) {
    const j = i + Math.floor(Math.random() * (pool.length - i));
    [pool[i], pool[j]] = [pool[j]!, pool[i]!];
  }
  return pool.slice(0, count);
}
