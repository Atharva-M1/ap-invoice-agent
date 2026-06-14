"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { OutcomeLabel, StatusBadge } from "@/components/invoices/status-badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatMoney, formatRelative } from "@/lib/format";
import type { InvoiceSummary } from "@/lib/types";

export function InvoiceTable({
  items,
  emptyText = "No invoices yet.",
}: {
  items: InvoiceSummary[];
  emptyText?: string;
}) {
  if (items.length === 0) {
    return (
      <div className="rounded-lg border border-border/60 bg-card/30 p-10 text-center text-sm text-muted-foreground">
        {emptyText}
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-border/60 bg-card/30">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Invoice #</TableHead>
            <TableHead>Vendor</TableHead>
            <TableHead>Total</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Outcome</TableHead>
            <TableHead>Uploaded</TableHead>
            <TableHead className="text-right">{""}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {items.map((inv) => (
            <TableRow key={inv.id} className="group">
              <TableCell className="font-mono text-xs">{inv.invoice_number}</TableCell>
              <TableCell className="max-w-[260px] truncate">
                {inv.vendor_name ?? <span className="text-muted-foreground">—</span>}
              </TableCell>
              <TableCell className="tabular-nums">{formatMoney(inv.total_amount, inv.currency)}</TableCell>
              <TableCell><StatusBadge status={inv.status} /></TableCell>
              <TableCell className="text-sm text-muted-foreground">
                <OutcomeLabel outcome={inv.match_outcome} />
              </TableCell>
              <TableCell className="text-sm text-muted-foreground">
                {formatRelative(inv.uploaded_at)}
              </TableCell>
              <TableCell className="text-right">
                <Link
                  href={`/invoices/${inv.id}`}
                  className="inline-flex items-center gap-1 text-sm text-primary opacity-0 transition-opacity group-hover:opacity-100"
                >
                  View <ArrowRight className="h-3 w-3" />
                </Link>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
