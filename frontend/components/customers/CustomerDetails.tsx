"use client";

import { useCallback } from "react";

import DetailList from "@/components/ui/DetailList";
import Modal from "@/components/ui/Modal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { customersApi } from "@/lib/api/customers";
import type { UUID } from "@/lib/api/types";
import { customerName } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

/** Loads the latest record from GET /customers/{id}. */
export default function CustomerDetails({ id, onClose }: { id: UUID; onClose: () => void }) {
  const loader = useCallback((signal: AbortSignal) => customersApi.get(id, signal), [id]);
  const { data: customer, error, loading, reload } = useApiData(loader);

  return (
    <Modal title={customer ? customerName(customer) : "Customer details"} description={customer?.customer_code} onClose={onClose} size="lg">
      {loading && !customer ? (
        <LoadingState label="Loading customer..." />
      ) : error && !customer ? (
        <ErrorState error={error} onRetry={reload} />
      ) : customer ? (
        <DetailList
          items={[
            { label: "Customer code", value: customer.customer_code },
            { label: "Type", value: customer.customer_type === "BUSINESS" ? "Business" : "Individual" },
            { label: "Company name", value: customer.company_name },
            { label: "Contact name", value: [customer.first_name, customer.last_name].filter(Boolean).join(" ") || null },
            { label: "Email", value: customer.email },
            { label: "Phone", value: customer.phone },
            { label: "Status", value: customer.is_active ? "Active" : "Inactive" },
            { label: "Customer ID", value: <span className="font-mono text-xs">{customer.id}</span> },
          ]}
        />
      ) : null}
    </Modal>
  );
}
