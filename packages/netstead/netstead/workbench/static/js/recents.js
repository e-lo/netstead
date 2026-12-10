// The Open menu's recent networks (pure: no DOM, no imports). `stored` is what header.js keeps in localStorage:
// `[{source, label}]`, newest first. Entries without a source are skipped, a path listed twice keeps its newest
// label, and at most `limit` entries are returned, in stored order. The click tour's copy of the sample is never one:
// it lives in a temporary folder that is gone once the tour ends.

const baseName = source => source.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || source;

// Whether `source` is inside a click-tour folder (netstead.setup.tour.make_tour_folder names it netstead-tour-*).
export function isTourCopy(source) {
  return String(source).split(/[\\/]/).some(part => part.startsWith("netstead-tour-"));
}

export function recentEntries(stored, limit = 3) {
  const out = [], seen = new Set();
  for (const r of Array.isArray(stored) ? stored : []) {
    if (!r || typeof r !== "object" || !r.source || isTourCopy(r.source)) continue;
    const path = String(r.source);
    if (seen.has(path)) continue;
    seen.add(path);
    out.push({ label: r.label ? String(r.label) : baseName(path), path });
    if (out.length >= limit) break;
  }
  return out;
}
