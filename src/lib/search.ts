// The search box on /quotes/, /library/ and /people/: every word typed must appear somewhere in
// the text, in any order, ignoring capitals and accents.
export const norm = (s: string) => s.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[’']/g, "'");

export function matcher(query: string) {
  const words = norm(query).split(/\s+/).filter(Boolean);
  return (normalized: string) => words.every((w) => normalized.includes(w));
}
