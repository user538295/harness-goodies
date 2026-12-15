// C4 — Evidence ingestion: normalized findings from optional sources, mapped to rubric item ids.
namespace EvidenceContract;

enum EvidenceSource { cleanCodeReview, openCodeReview }

model EvidenceRecord {
  source: EvidenceSource;
  /** Source rule or category, e.g. a clean-code-review check id. */
  sourceRuleId: string;
  /** Rubric item the finding supports. */
  itemId: string;
  severity: string;
  file: string;
  startLine: int32;
  endLine?: int32;
  text: string;
}

model SourceNote {
  source: EvidenceSource;
  /** Why a source produced nothing: not installed, or failed with this message. */
  note: string;
}

model IngestResult {
  /** Empty when the source is not installed: an absent source is a normal state. */
  records: EvidenceRecord[];
  sourcesRun: EvidenceSource[];
  /** Visible notes for sources that failed or were skipped. */
  notes: SourceNote[];
}

interface EvidenceIngester {
  ingest(projectPath: string): IngestResult;
}
