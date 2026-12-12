import { api } from "./client";
import type { QualityReport } from "./types";

export const dataQualityApi = {
  report: (signal?: AbortSignal) => api.get<QualityReport>("/data-quality", signal),
};
