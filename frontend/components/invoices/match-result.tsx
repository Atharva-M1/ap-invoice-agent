"use client";

import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, XCircle } from "lucide-react";
import { useState } from "react";

import { DecisionBadge, OutcomeLabel } from "@/components/invoices/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { Decision, MatchResultRead } from "@/lib/types";

const DECISION_STYLES: Record<Decision, { bg: string; text: string; icon: React.ElementType }> = {
  auto_approve: { bg: "bg-emerald-500/10 border-emerald-500/30", text: "text-emerald-300", icon: CheckCircle2 },
  route_clerk: { bg: "bg-amber-500/10 border-amber-500/30", text: "text-amber-300", icon: AlertTriangle },
  route_manager: { bg: "bg-orange-500/10 border-orange-500/30", text: "text-orange-300", icon: AlertTriangle },
  reject: { bg: "bg-rose-500/10 border-rose-500/30", text: "text-rose-300", icon: XCircle },
};

export function MatchResultPanel({ match }: { match: MatchResultRead | null }) {
  const [open, setOpen] = useState(true);

  if (!match) {
    return (
      <Card>
        <CardContent className="py-6">
          <p className="text-sm text-muted-foreground">
            Match result will appear here when the agent finishes.
          </p>
        </CardContent>
      </Card>
    );
  }

  const style = DECISION_STYLES[match.decision];
  const Icon = style.icon;

  return (
    <Card className={cn("border", style.bg)}>
      <CardContent className="space-y-3 py-5">
        <div className="flex items-start gap-3">
          <Icon className={cn("mt-0.5 h-5 w-5 shrink-0", style.text)} />
          <div className="flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <DecisionBadge decision={match.decision} />
              <span className="text-sm text-muted-foreground">·</span>
              <OutcomeLabel outcome={match.match_outcome} />
              <span className="ml-auto text-xs text-muted-foreground">
                confidence {(match.confidence * 100).toFixed(1)}%
              </span>
            </div>
            <p className="mt-2 text-sm leading-relaxed">{match.justification}</p>
          </div>
        </div>

        {match.exceptions.length > 0 && (
          <button
            type="button"
            className="flex w-full items-center gap-1 border-t border-border/40 pt-3 text-xs text-muted-foreground hover:text-foreground"
            onClick={() => setOpen((v) => !v)}
          >
            {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
            {match.exceptions.length} exception{match.exceptions.length === 1 ? "" : "s"}
          </button>
        )}

        {open && match.exceptions.length > 0 && (
          <ul className="space-y-2">
            {match.exceptions.map((e, i) => (
              <li
                key={i}
                className="rounded-md border border-border/60 bg-background/40 px-3 py-2 text-xs"
              >
                <div className="flex items-center gap-2">
                  <span className="font-medium">{e.type}</span>
                  <span className="text-muted-foreground">· {e.severity}</span>
                  {e.line_number != null && (
                    <span className="text-muted-foreground">· line {e.line_number}</span>
                  )}
                  {e.sku && <span className="font-mono text-muted-foreground">· {e.sku}</span>}
                </div>
                <div className="mt-1 text-muted-foreground">{e.details}</div>
                {(e.expected || e.actual) && (
                  <div className="mt-1 text-muted-foreground">
                    expected <code className="font-mono">{e.expected ?? "—"}</code> · got{" "}
                    <code className="font-mono">{e.actual ?? "—"}</code>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
