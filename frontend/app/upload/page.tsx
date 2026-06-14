"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Dropzone } from "@/components/upload/dropzone";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useUploadInvoice } from "@/hooks/use-invoices";

export default function UploadPage() {
  const router = useRouter();
  const upload = useUploadInvoice();
  const [filename, setFilename] = useState<string | null>(null);

  const handleFile = async (file: File) => {
    setFilename(file.name);
    try {
      const inv = await upload.mutateAsync(file);
      toast.success(`Uploaded ${file.name}`, {
        description: "Processing started…",
      });
      router.push(`/invoices/${inv.id}`);
    } catch (e) {
      toast.error("Upload failed", { description: (e as Error).message });
    }
  };

  return (
    <div className="mx-auto max-w-3xl px-8 py-6">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold">Upload invoice</h1>
        <p className="text-sm text-muted-foreground">
          Drop a vendor PDF; the agent will extract, match against the PO/GRN, and decide.
        </p>
      </header>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">New invoice PDF</CardTitle>
        </CardHeader>
        <CardContent>
          <Dropzone onFile={handleFile} busy={upload.isPending} filename={filename} />
          <p className="mt-4 text-xs text-muted-foreground">
            PDFs only. The system extracts vendor, PO number, line items and totals using GPT-4o
            vision, then runs a deterministic 3-way match. Processing typically takes 3–8 seconds.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
