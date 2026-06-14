"use client";

import { ExternalLink } from "lucide-react";

import { api } from "@/lib/api";

export function PdfViewer({ invoiceId }: { invoiceId: string }) {
  const url = api.invoicePdfUrl(invoiceId);
  return (
    <div className="overflow-hidden rounded-lg border border-border/60 bg-card/30">
      <div className="flex items-center justify-between border-b border-border/60 px-3 py-2 text-xs text-muted-foreground">
        <span>Invoice PDF</span>
        <a
          href={url}
          target="_blank"
          rel="noopener"
          className="inline-flex items-center gap-1 hover:text-foreground"
        >
          Open <ExternalLink className="h-3 w-3" />
        </a>
      </div>
      <object data={url} type="application/pdf" className="h-[820px] w-full">
        <div className="flex h-[820px] items-center justify-center text-sm text-muted-foreground">
          Your browser cannot display this PDF inline.{" "}
          <a className="ml-1 underline" href={url} target="_blank" rel="noopener">
            Open in new tab
          </a>
        </div>
      </object>
    </div>
  );
}
