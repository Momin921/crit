import { readFileSync } from "node:fs";

// Builds /podcast/ plus one page per series from podcast.json.
export default function () {
  const pod = JSON.parse(readFileSync(new URL("./podcast.json", import.meta.url), "utf8"));
  const names = Object.fromEntries(pod.series.map((s) => [s.slug, s.name]));
  const eps = pod.episodes
    .map((e) => ({ ...e, seriesName: names[e.series] }))
    .sort((a, b) => b.date.localeCompare(a.date));
  return [
    { url: "/podcast/", title: pod.title, series: null, episodes: eps },
    ...pod.series.map((s) => ({
      url: `/podcast/${s.slug}/`,
      title: `${s.name} · 1030`,
      series: s,
      episodes: eps.filter((e) => e.series === s.slug),
    })),
  ];
}
