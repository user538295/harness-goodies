// C5 — Judged-item result: what a parallel judging agent returns and the evidence validator checks.
namespace JudgmentContract;

model EvidenceRef {
  file: string;
  line: int32;
}

model JudgedScore {
  itemId: string;
  /** 1-5, or absent when the item does not apply. */
  score?: int32;
  notApplicable: boolean;
  matchedAnchor?: string;
  /** Mandatory for every score; a score without a valid reference is rejected. */
  evidence: EvidenceRef[];
  rationale: string;
}

model SliceResult {
  sliceId: string;
  scores: JudgedScore[];
  /** Files the slice was given to read; a shortfall is assigned minus read. */
  assignedFiles: string[];
  filesRead: string[];
}

model Shortfall {
  sliceId: string;
  unreadFiles: string[];
}

model MergeResult {
  scores: JudgedScore[];
  shortfalls: Shortfall[];
}

model Rejection {
  itemId: string;
  reason: string;
}

interface EvidenceValidator {
  /** Checks that each file exists and each line is in range; returns items to re-score. */
  validate(projectPath: string, result: SliceResult): Rejection[];
}

interface JudgmentMerger {
  /** Combines slice results into one score per item and reports slices that read fewer files than assigned. */
  merge(results: SliceResult[]): MergeResult;
}
