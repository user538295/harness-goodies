// C6 — Scored results to workbook: the fixed layout later comparison depends on.
import "./code-quality-scoring-rubric-contract.tsp";

namespace WorkbookContract;

using RubricContract;

enum RowStatus { scored, notApplicable, unscored }

enum ScoreType { measured, judged, judgedToolUnavailable }

model ScoreRow {
  itemId: string;
  area: string;
  type: ScoreType;
  extra: boolean;
  /** The Status cell shows "scored", "not applicable" or "unscored". notApplicable and unscored rows carry no score and are excluded from totals; unscored shows the rationale "unscored: no valid evidence". */
  status: RowStatus;
  score?: int32;
  matchedAnchor?: string;
  evidence: string;
  rationale: string;
}

model AreaSummary {
  area: string;
  average?: float64;
  scored: int32;
  total: int32;
}

model Summary {
  areas: AreaSummary[];
  /** Mean of the area averages, equal weight per area; absent when no item is scored. */
  overall?: float64;
  scoredItems: int32;
  totalItems: int32;
}

model RunInfo {
  date: utcDateTime;
  project: string;
  commit?: string;
  rubricVersion: string;
  languages: string[];
  layers: string[];
  toolsRan: string[];
  /** Checks that used the network (empty by default). */
  onlineChecks: string[];
  filesRead: int32;
}

model WorkbookInput {
  rows: ScoreRow[];
  summary: Summary;
  runInfo: RunInfo;
  /** Source of the Rubric sheet: every item and its anchors. */
  rubric: Rubric;
}

interface WorkbookWriter {
  /** Writes sheets Summary, Scores, Rubric, Run Info; formula cells also carry cached values. Returns the file path. */
  write(input: WorkbookInput, outputFolder: string): string;
}
