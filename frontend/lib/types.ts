// Types mirroring backend Pydantic models (kept hand-synced).

export type InvoiceStatus =
  | "uploaded"
  | "extracting"
  | "extracted"
  | "matching"
  | "auto_approved"
  | "pending_review"
  | "approved"
  | "rejected"
  | "failed";

export type MatchOutcome =
  | "clean_match"
  | "price_variance"
  | "qty_short"
  | "qty_over"
  | "missing_grn"
  | "missing_po"
  | "unauthorized_vendor"
  | "duplicate_invoice"
  | "vendor_not_found"
  | "line_count_mismatch"
  | "total_mismatch";

export type Decision = "auto_approve" | "route_clerk" | "route_manager" | "reject";

export interface InvoiceSummary {
  id: string;
  invoice_number: string;
  vendor_id: string | null;
  vendor_name: string | null;
  po_id: string | null;
  status: InvoiceStatus;
  total_amount: number | null;
  currency: string | null;
  uploaded_at: string;
  processed_at: string | null;
  match_outcome: MatchOutcome | null;
  decision: Decision | null;
}

export interface InvoiceListResponse {
  items: InvoiceSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface ExtractedLine {
  line_number: number;
  sku: string | null;
  description: string;
  qty: string;
  unit_price: string;
  line_total: string;
}

export interface ExtractedInvoice {
  vendor_name: string;
  invoice_number: string;
  invoice_date: string;
  po_number: string | null;
  currency: string;
  subtotal: string;
  tax: string;
  total: string;
  lines: ExtractedLine[];
}

export interface LineException {
  type: MatchOutcome;
  severity: "low" | "medium" | "high";
  line_number: number | null;
  sku: string | null;
  details: string;
  expected: string | null;
  actual: string | null;
}

export interface MatchResultRead {
  match_outcome: MatchOutcome;
  decision: Decision;
  confidence: number;
  justification: string;
  exceptions: LineException[];
  created_at: string;
}

export interface AuditEntry {
  action: string;
  actor: string;
  payload: Record<string, unknown> | null;
  created_at: string;
}

export interface InvoiceDetail extends InvoiceSummary {
  raw_pdf_path: string;
  extracted_data: ExtractedInvoice | null;
  trace_id: string | null;
  trace_url: string | null;
  match_result: MatchResultRead | null;
  audit: AuditEntry[];
}

export interface SummaryMetrics {
  total: number;
  auto_approved: number;
  pending: number;
  approved: number;
  rejected: number;
  failed: number;
  auto_approval_rate: number;
  avg_processing_seconds: number | null;
}

export interface ExceptionCount {
  type: MatchOutcome;
  count: number;
}

export interface DailyCount {
  date: string;
  auto_approved: number;
  pending_review: number;
  approved: number;
  rejected: number;
  failed: number;
}
