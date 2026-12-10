import { api } from "./client";
import type { StockLevel, StockMovement, StockMovementInput, StockMovementResult, UUID } from "./types";

export const inventoryApi = {
  levels: (signal?: AbortSignal) => api.get<StockLevel[]>("/inventory", signal),
  level: (productId: UUID, signal?: AbortSignal) => api.get<StockLevel>(`/inventory/${encodeURIComponent(productId)}`, signal),
  movements: (signal?: AbortSignal) => api.get<StockMovement[]>("/inventory/movements", signal),
  movementsFor: (productId: UUID, signal?: AbortSignal) =>
    api.get<StockMovement[]>(`/inventory/movements?product_id=${encodeURIComponent(productId)}`, signal),
  recordMovement: (input: StockMovementInput) => api.post<StockMovementResult>("/inventory/movements", input),
  setReorderLevel: (productId: UUID, reorderLevel: number) =>
    api.put<StockLevel>(`/inventory/${encodeURIComponent(productId)}/reorder-level`, { reorder_level: reorderLevel }),
};
