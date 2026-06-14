"use client";

import { InvoiceTable } from "@/components/invoices/invoice-table";
import { Skeleton } from "@/components/ui/skeleton";
import { useInvoiceList } from "@/hooks/use-invoices";

export default function QueuePage() {
  const { data, isLoading } = useInvoiceList({ status: "pending_review", pageSize: 100 });

  return (
    <div className="px-8 py-6">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold">Review queue</h1>
        <p className="text-sm text-muted-foreground">
          {data ? `${data.total} invoices awaiting a human decision.` : "Loading…"}
        </p>
      </header>
      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      ) : (
        <InvoiceTable
          items={data?.items ?? []}
          emptyText="Nothing pending — the agent is keeping up."
        />
      )}
    </div>
  );
}
