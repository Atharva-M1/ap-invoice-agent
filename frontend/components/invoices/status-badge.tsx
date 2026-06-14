import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { Decision, InvoiceStatus, MatchOutcome } from "@/lib/types";

const STATUS_COLORS: Record<InvoiceStatus, string> = {
  uploaded: "bg-zinc-500/15 text-zinc-300 ring-zinc-500/30",
  extracting: "bg-blue-500/15 text-blue-300 ring-blue-500/30",
  extracted: "bg-blue-500/15 text-blue-300 ring-blue-500/30",
  matching: "bg-blue-500/15 text-blue-300 ring-blue-500/30",
  auto_approved: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  pending_review: "bg-amber-500/15 text-amber-300 ring-amber-500/30",
  approved: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  rejected: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
  failed: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
};

const STATUS_LABELS: Record<InvoiceStatus, string> = {
  uploaded: "Uploaded",
  extracting: "Extracting…",
  extracted: "Extracted",
  matching: "Matching…",
  auto_approved: "Auto-approved",
  pending_review: "Pending review",
  approved: "Approved",
  rejected: "Rejected",
  failed: "Failed",
};

export function StatusBadge({ status, className }: { status: InvoiceStatus; className?: string }) {
  return (
    <Badge variant="outline" className={cn("ring-1", STATUS_COLORS[status], className)}>
      {STATUS_LABELS[status]}
    </Badge>
  );
}

const DECISION_COLORS: Record<Decision, string> = {
  auto_approve: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  route_clerk: "bg-amber-500/15 text-amber-300 ring-amber-500/30",
  route_manager: "bg-orange-500/15 text-orange-300 ring-orange-500/30",
  reject: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
};
const DECISION_LABELS: Record<Decision, string> = {
  auto_approve: "Auto-approve",
  route_clerk: "Route to clerk",
  route_manager: "Route to manager",
  reject: "Reject",
};

export function DecisionBadge({ decision, className }: { decision: Decision; className?: string }) {
  return (
    <Badge variant="outline" className={cn("ring-1", DECISION_COLORS[decision], className)}>
      {DECISION_LABELS[decision]}
    </Badge>
  );
}

const OUTCOME_LABELS: Record<MatchOutcome, string> = {
  clean_match: "Clean match",
  price_variance: "Price variance",
  qty_short: "Quantity short",
  qty_over: "Quantity over",
  missing_grn: "Missing GRN",
  missing_po: "Missing PO",
  unauthorized_vendor: "Unauthorized vendor",
  duplicate_invoice: "Duplicate invoice",
  vendor_not_found: "Vendor not found",
  line_count_mismatch: "Line count mismatch",
  total_mismatch: "Total mismatch",
};

export function OutcomeLabel({ outcome }: { outcome: MatchOutcome | null | undefined }) {
  if (!outcome) return <span className="text-muted-foreground">—</span>;
  return <span>{OUTCOME_LABELS[outcome] ?? outcome}</span>;
}
