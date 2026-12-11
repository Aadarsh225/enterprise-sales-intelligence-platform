import { api } from "./client";
import { queryString } from "./query";
import type {
  Customer,
  CustomerAddress,
  CustomerAddressInput,
  CustomerInput,
  CustomerQuery,
  Page,
  PurchaseHistory,
  UUID,
} from "./types";

const base = (id: UUID) => `/customers/${encodeURIComponent(id)}`;

export const customersApi = {
  list: (signal?: AbortSignal) => api.get<Customer[]>("/customers", signal),
  /** One page of customers; `limit` is always sent so the backend returns a page. */
  page: (query: CustomerQuery & { limit: number }, signal?: AbortSignal) =>
    api.get<Page<Customer>>(`/customers${queryString(query)}`, signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<Customer>(base(id), signal),
  create: (input: CustomerInput) => api.post<Customer>("/customers", input),
  update: (id: UUID, input: CustomerInput) => api.put<Customer>(base(id), input),
  remove: (id: UUID) => api.delete<Customer>(base(id)),

  addresses: (id: UUID, signal?: AbortSignal) => api.get<CustomerAddress[]>(`${base(id)}/addresses`, signal),
  addAddress: (id: UUID, input: CustomerAddressInput) => api.post<CustomerAddress>(`${base(id)}/addresses`, input),
  updateAddress: (id: UUID, addressId: UUID, input: CustomerAddressInput) =>
    api.put<CustomerAddress>(`${base(id)}/addresses/${encodeURIComponent(addressId)}`, input),
  removeAddress: (id: UUID, addressId: UUID) =>
    api.delete<CustomerAddress>(`${base(id)}/addresses/${encodeURIComponent(addressId)}`),

  purchaseHistory: (id: UUID, signal?: AbortSignal) => api.get<PurchaseHistory>(`${base(id)}/purchase-history`, signal),
};
