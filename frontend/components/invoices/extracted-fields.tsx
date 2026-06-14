import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ExtractedInvoice } from "@/lib/types";

function Field({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <div className="text-xs uppercase tracking-wide text-muted-foreground">{label}</div>
      <div className="mt-0.5 text-sm font-medium">{value ?? "—"}</div>
    </div>
  );
}

export function ExtractedFields({ extracted }: { extracted: ExtractedInvoice | null }) {
  if (!extracted) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Extracted fields</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">
            No extraction yet — the agent has not finished processing.
          </p>
        </CardContent>
      </Card>
    );
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">Extracted fields</CardTitle>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          <Field label="Vendor" value={extracted.vendor_name} />
          <Field label="Invoice #" value={extracted.invoice_number} />
          <Field label="PO #" value={extracted.po_number ?? "—"} />
          <Field label="Date" value={extracted.invoice_date} />
          <Field label="Currency" value={extracted.currency} />
          <Field label="Total" value={`${extracted.currency} ${extracted.total}`} />
        </div>

        <div>
          <div className="mb-2 text-xs uppercase tracking-wide text-muted-foreground">
            Line items ({extracted.lines.length})
          </div>
          <div className="rounded-md border border-border/60">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-10">#</TableHead>
                  <TableHead>SKU</TableHead>
                  <TableHead>Description</TableHead>
                  <TableHead className="text-right">Qty</TableHead>
                  <TableHead className="text-right">Unit price</TableHead>
                  <TableHead className="text-right">Line total</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {extracted.lines.map((ln) => (
                  <TableRow key={ln.line_number}>
                    <TableCell>{ln.line_number}</TableCell>
                    <TableCell className="font-mono text-xs">{ln.sku ?? "—"}</TableCell>
                    <TableCell className="max-w-[260px] truncate">{ln.description}</TableCell>
                    <TableCell className="text-right tabular-nums">{ln.qty}</TableCell>
                    <TableCell className="text-right tabular-nums">{ln.unit_price}</TableCell>
                    <TableCell className="text-right tabular-nums">{ln.line_total}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
