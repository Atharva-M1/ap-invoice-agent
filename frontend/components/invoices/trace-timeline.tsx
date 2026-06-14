import { ExternalLink } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDateTime } from "@/lib/format";
import type { AuditEntry } from "@/lib/types";

export function TraceTimeline({
  audit,
  traceUrl,
}: {
  audit: AuditEntry[];
  traceUrl: string | null;
}) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle className="text-sm">Agent timeline</CardTitle>
        {traceUrl ? (
          <a
            href={traceUrl}
            target="_blank"
            rel="noopener"
            className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
          >
            View full Langfuse trace <ExternalLink className="h-3 w-3" />
          </a>
        ) : null}
      </CardHeader>
      <CardContent>
        {audit.length === 0 ? (
          <p className="text-sm text-muted-foreground">No timeline events yet.</p>
        ) : (
          <ol className="space-y-3">
            {audit.map((e, i) => (
              <li key={i} className="relative flex gap-3 pl-4">
                <span className="absolute left-0 top-1.5 h-2 w-2 rounded-full bg-primary/70" />
                {i < audit.length - 1 && (
                  <span className="absolute left-[3px] top-3 h-full w-[2px] bg-border/60" />
                )}
                <div className="flex-1 pb-1">
                  <div className="flex flex-wrap items-baseline gap-2">
                    <span className="text-sm font-medium">{e.action}</span>
                    <span className="text-xs text-muted-foreground">by {e.actor}</span>
                  </div>
                  <div className="text-xs text-muted-foreground">{formatDateTime(e.created_at)}</div>
                  {e.payload && Object.keys(e.payload).length > 0 && (
                    <pre className="mt-1 max-h-32 overflow-auto rounded bg-muted/30 p-2 font-mono text-[10px] text-muted-foreground">
                      {JSON.stringify(e.payload, null, 2)}
                    </pre>
                  )}
                </div>
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}
