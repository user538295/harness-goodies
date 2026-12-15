// C1 — Rubric data file: the single source of truth read by the loader, judge prompts and the workbook writer.
namespace RubricContract;

enum ItemType { measured, judged }

enum Applicability { always, ui, database, api, personalData }

/** One sentence each for 1, 3 and 5; 2 and 4 sit between them. */
model Anchors {
  one: string;
  three: string;
  five: string;
}

/** How a measured item turns a tool number into a 1-5 score. */
model MeasuredSpec {
  toolId: string;
  /** Upper bounds that separate the five score bands; the mapping lives in data, not code. */
  thresholds: float64[];
  higherIsBetter: boolean;
}

model RubricItem {
  /** Permanent: never reused or renumbered. */
  id: string;
  area: string;
  type: ItemType;
  extra: boolean;
  appliesTo: Applicability;
  anchors: Anchors;
  measured?: MeasuredSpec;
}

model Area {
  id: string;
  name: string;
}

model Rubric {
  version: string;
  areas: Area[];
  items: RubricItem[];
}

interface RubricSource {
  /** Rejects duplicate ids, missing anchors, a measured item without a spec, an unknown area. */
  load(path: string): Rubric;
}
