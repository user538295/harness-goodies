// C3 — Measuring-tool adapter: one adapter per tool, reading reports or running installed analyzers on source only.
namespace MeasurementContract;

enum MeasurementStatus { ok, unavailable }

model Measurement {
  itemId: string;
  status: MeasurementStatus;
  /** Raw tool number; absent when unavailable. */
  value?: float64;
  tool: string;
  toolVersion?: string;
  /** Present when the tool can point at a location. */
  evidence?: string;
}

interface MeasuringAdapter {
  available(): boolean;
  /** True when the tool looks things up online; such an adapter runs only when the user opted in, otherwise the item falls back to judged. */
  requiresNetwork(): boolean;
  /** Never executes project code; unavailable means the item falls back to judged. */
  measure(projectPath: string, itemId: string): Measurement;
}
