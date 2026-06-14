import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { InvoiceStatus } from "@/lib/types";

export const invoiceKeys = {
  all: ["invoices"] as const,
  list: (status?: InvoiceStatus, page = 1) => ["invoices", "list", { status, page }] as const,
  detail: (id: string) => ["invoices", "detail", id] as const,
  metricsSummary: ["metrics", "summary"] as const,
  metricsExceptions: ["metrics", "exceptions"] as const,
  metricsDaily: (days: number) => ["metrics", "daily", days] as const,
};

const REFETCHING_STATUSES = new Set<InvoiceStatus>(["uploaded", "extracting", "extracted", "matching"]);

export function useInvoiceList(params: { status?: InvoiceStatus; page?: number; pageSize?: number } = {}) {
  return useQuery({
    queryKey: invoiceKeys.list(params.status, params.page ?? 1),
    queryFn: () => api.listInvoices(params),
    refetchInterval: (q) => {
      const data = q.state.data;
      if (!data) return false;
      return data.items.some((i) => REFETCHING_STATUSES.has(i.status)) ? 2000 : false;
    },
  });
}

export function useInvoiceDetail(id: string) {
  return useQuery({
    queryKey: invoiceKeys.detail(id),
    queryFn: () => api.getInvoice(id),
    refetchInterval: (q) => {
      const data = q.state.data;
      if (!data) return 2000;
      return REFETCHING_STATUSES.has(data.status) ? 1500 : false;
    },
  });
}

export function useUploadInvoice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => api.uploadInvoice(file),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: invoiceKeys.all });
      qc.invalidateQueries({ queryKey: invoiceKeys.metricsSummary });
    },
  });
}

export function useApproveInvoice(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ actor, note }: { actor: string; note?: string }) =>
      api.approveInvoice(id, actor, note),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: invoiceKeys.detail(id) });
      qc.invalidateQueries({ queryKey: invoiceKeys.all });
      qc.invalidateQueries({ queryKey: invoiceKeys.metricsSummary });
    },
  });
}

export function useRejectInvoice(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ actor, reason }: { actor: string; reason: string }) =>
      api.rejectInvoice(id, actor, reason),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: invoiceKeys.detail(id) });
      qc.invalidateQueries({ queryKey: invoiceKeys.all });
      qc.invalidateQueries({ queryKey: invoiceKeys.metricsSummary });
    },
  });
}

export function useMetricsSummary() {
  return useQuery({
    queryKey: invoiceKeys.metricsSummary,
    queryFn: () => api.metricsSummary(),
    refetchInterval: 5000,
  });
}

export function useMetricsExceptions() {
  return useQuery({
    queryKey: invoiceKeys.metricsExceptions,
    queryFn: () => api.metricsExceptions(),
    refetchInterval: 10000,
  });
}

export function useMetricsDaily(days = 30) {
  return useQuery({
    queryKey: invoiceKeys.metricsDaily(days),
    queryFn: () => api.metricsDaily(days),
    refetchInterval: 30000,
  });
}
