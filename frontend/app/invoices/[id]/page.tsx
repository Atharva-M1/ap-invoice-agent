"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { ActionBar } from "@/components/invoices/action-bar";
import { ExtractedFields } from "@/components/invoices/extracted-fields";
import { MatchResultPanel } from "@/components/invoices/match-result";
import { PdfViewer } from "@/components/invoices/pdf-viewer";
import { StatusBadge } from "@/components/invoices/status-badge";
import { TraceTimeline } from "@/components/invoices/trace-timeline";
import { Skeleton } from "@/components/ui/skeleton";
import { useInvoiceDetail } from "@/hooks/use-invoices";
import { formatMoney } from "@/lib/format";

export default function InvoiceDetailPage() {
  const params = useParams<{ id: string }>();
  const { data, isLoading, error } = useInvoiceDetail(params.id);

  if (isLoading) {
    return (
      <div className="px-8 py-6">
        <Skeleton className="mb-4 h-8 w-64" />
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Skeleton className="h-[800px] w-full" />
          <div className="space-y-4">
            <Skeleton className="h-40 w-full" />
            <Skeleton className="h-40 w-full" />
            <Skeleton className="h-40 w-full" />
          </div>
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="px-8 py-6 text-sm text-muted-foreground">
        Could not load invoice. {(error as Error | undefined)?.message}
      </div>
    );
  }

  return (
    <div className="px-8 py-6">
      <Link
        href="/invoices"
        className="mb-3 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-3 w-3" /> Back to invoices
      </Link>
      <header className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-mono text-xl font-semibold">{data.invoice_number}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <span>{data.vendor_name ?? "Unknown vendor"}</span>
            <span>·</span>
            <span className="tabular-nums">{formatMoney(data.total_amount, data.currency)}</span>
            <span>·</span>
            <StatusBadge status={data.status} />
          </div>
        </div>
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div>
          <PdfViewer invoiceId={data.id} />
        </div>
        <div className="space-y-4">
          <MatchResultPanel match={data.match_result} />
          <ExtractedFields extracted={data.extracted_data} />
          <TraceTimeline audit={data.audit} traceUrl={data.trace_url} />
        </div>
      </div>

      <ActionBar invoice={data} />
    </div>
  );
}
