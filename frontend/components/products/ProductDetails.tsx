"use client";

import { useCallback } from "react";

import DetailList from "@/components/ui/DetailList";
import Modal from "@/components/ui/Modal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { productsApi } from "@/lib/api/products";
import type { UUID } from "@/lib/api/types";
import { formatCurrency, formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

const mono = (value: string | null) => (value ? <span className="font-mono text-xs">{value}</span> : null);

/** Loads the latest record from GET /products/{id}. */
interface ProductDetailsProps {
  id: UUID;
  /** Names for the product's category and supplier ids, from the catalogue lists. */
  categoryName: Map<UUID, string>;
  supplierName: Map<UUID, string>;
  onClose: () => void;
}

export default function ProductDetails({ id, categoryName, supplierName, onClose }: ProductDetailsProps) {
  const loader = useCallback((signal: AbortSignal) => productsApi.get(id, signal), [id]);
  const { data: product, error, loading, reload } = useApiData(loader);

  return (
    <Modal title={product?.name ?? "Product details"} description={product?.product_code} onClose={onClose} size="lg">
      {loading && !product ? (
        <LoadingState label="Loading product..." />
      ) : error && !product ? (
        <ErrorState error={error} onRetry={reload} />
      ) : product ? (
        <DetailList
          items={[
            { label: "Product code", value: product.product_code },
            { label: "SKU", value: product.sku },
            { label: "Name", value: product.name },
            { label: "Status", value: product.is_active ? "Active" : "Inactive" },
            { label: "Unit price", value: formatCurrency(product.unit_price) },
            { label: "Cost price", value: formatCurrency(product.cost_price) },
            { label: "Quantity on hand", value: formatNumber(product.quantity_on_hand) },
            { label: "Description", value: product.description },
            { label: "Category", value: product.category_id ? (categoryName.get(product.category_id) ?? mono(product.category_id)) : null },
            { label: "Supplier", value: product.supplier_id ? (supplierName.get(product.supplier_id) ?? mono(product.supplier_id)) : null },
            { label: "Product ID", value: mono(product.id) },
          ]}
        />
      ) : null}
    </Modal>
  );
}
