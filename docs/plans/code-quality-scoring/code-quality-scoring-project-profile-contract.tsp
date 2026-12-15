// C2 — Project profile: what the detector hands to the runner, applicability resolution, the warning and Run Info.
namespace ProjectProfileContract;

model Layers {
  ui: boolean;
  database: boolean;
  api: boolean;
  tests: boolean;
  personalData: boolean;
}

model Size {
  files: int32;
  lines: int32;
  estimatedTokens: int64;
}

model ProjectProfile {
  name: string;
  /** Absent for a non-git project. */
  commit?: string;
  languages: string[];
  layers: Layers;
  size: Size;
}

model SizeWarning {
  message: string;
  /** Advisory only: the run always continues. */
  blocking: false;
}

interface ProjectDetector {
  detect(projectPath: string): ProjectProfile;
}

/** Owned by the run-info and size-warning component, not by the detector. */
interface SizeAdvisor {
  warn(profile: ProjectProfile): SizeWarning | void;
}
