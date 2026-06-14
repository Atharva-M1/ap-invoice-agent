"use client";

import { Check, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useApproveInvoice, useRejectInvoice } from "@/hooks/use-invoices";
import type { InvoiceDetail } from "@/lib/types";

export function ActionBar({ invoice }: { invoice: InvoiceDetail }) {
  const approve = useApproveInvoice(invoice.id);
  const reject = useRejectInvoice(invoice.id);
  const [rejectOpen, setRejectOpen] = useState(false);
  const [reason, setReason] = useState("");

  const reviewable = invoice.status === "pending_review";

  if (!reviewable) return null;

  return (
    <>
      <div className="sticky bottom-0 z-10 mt-6 flex items-center justify-end gap-2 rounded-lg border border-border/60 bg-card/80 p-3 backdrop-blur">
        <span className="mr-auto text-sm text-muted-foreground">
          Reviewer action required for this invoice.
        </span>
        <Button
          variant="outline"
          onClick={() => setRejectOpen(true)}
          disabled={reject.isPending}
        >
          <X className="mr-1 h-4 w-4" /> Reject
        </Button>
        <Button
          onClick={async () => {
            try {
              await approve.mutateAsync({ actor: "reviewer@local" });
              toast.success("Invoice approved");
            } catch (e) {
              toast.error("Approve failed", { description: (e as Error).message });
            }
          }}
          disabled={approve.isPending}
        >
          <Check className="mr-1 h-4 w-4" /> Approve
        </Button>
      </div>

      <Dialog open={rejectOpen} onOpenChange={setRejectOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Reject invoice</DialogTitle>
            <DialogDescription>
              The vendor will need to resubmit. Provide a short reason for the audit log.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="reason">Reason</Label>
            <Textarea
              id="reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Quantities exceed received goods"
              rows={4}
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setRejectOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={!reason.trim() || reject.isPending}
              onClick={async () => {
                try {
                  await reject.mutateAsync({ actor: "reviewer@local", reason });
                  toast.success("Invoice rejected");
                  setRejectOpen(false);
                } catch (e) {
                  toast.error("Reject failed", { description: (e as Error).message });
                }
              }}
            >
              Confirm reject
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
