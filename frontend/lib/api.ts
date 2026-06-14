import type {
  DailyCount,
  ExceptionCount,
  InvoiceDetail,
  InvoiceListResponse,
  InvoiceStatus,
  InvoiceSummary,
  SummaryMetrics,
} from "@/lib/types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const PREFIX = "/api/v1";

class ApiError extends Error {
  constructor(public status: number, public detail: string, public code?: string) {
    super(detail);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${PREFIX}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });
  if (!res.ok) {
    let detail = res.statusText;
    let code: string | undefined;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
      code = body.code;
    } catch {}
    throw new ApiError(res.status, detail, code);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  async uploadInvoice(file: File): Promise<InvoiceSummary> {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${API_URL}${PREFIX}/invoices`, {
      method: "POST",
      body: form,
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail = body.detail ?? detail;
      } catch {}
      throw new ApiError(res.status, detail);
    }
    return res.json();
  },

  listInvoices(params: { status?: InvoiceStatus; page?: number; pageSize?: number } = {}): Promise<InvoiceListResponse> {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.page) qs.set("page", String(params.page));
    if (params.pageSize) qs.set("page_size", String(params.pageSize));
    const suffix = qs.toString() ? `?${qs}` : "";
    return request<InvoiceListResponse>(`/invoices${suffix}`);
  },

  getInvoice(id: string): Promise<InvoiceDetail> {
    return request<InvoiceDetail>(`/invoices/${id}`);
  },

  processInvoice(id: string): Promise<InvoiceSummary> {
    return request<InvoiceSummary>(`/invoices/${id}/process`, { method: "POST" });
  },

  approveInvoice(id: string, actor: string, note?: string): Promise<InvoiceSummary> {
    return request<InvoiceSummary>(`/invoices/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ actor, note }),
    });
  },

  rejectInvoice(id: string, actor: string, reason: string): Promise<InvoiceSummary> {
    return request<InvoiceSummary>(`/invoices/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ actor, reason }),
    });
  },

  invoicePdfUrl(id: string): string {
    return `${API_URL}${PREFIX}/invoices/${id}/pdf`;
  },

  metricsSummary(): Promise<SummaryMetrics> {
    return request<SummaryMetrics>(`/metrics/summary`);
  },

  metricsExceptions(): Promise<ExceptionCount[]> {
    return request<ExceptionCount[]>(`/metrics/exceptions`);
  },

  metricsDaily(days = 30): Promise<DailyCount[]> {
    return request<DailyCount[]>(`/metrics/daily?days=${days}`);
  },
};

export { ApiError };
