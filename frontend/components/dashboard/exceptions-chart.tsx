"use client";

import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useMetricsExceptions } from "@/hooks/use-invoices";

const PALETTE = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)"];

export function ExceptionsChart() {
  const { data, isLoading } = useMetricsExceptions();

  const safe = (data ?? []).map((d) => ({ ...d }));

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">Exception type distribution</CardTitle>
      </CardHeader>
      <CardContent className="h-72">
        {isLoading ? (
          <Skeleton className="h-full w-full" />
        ) : safe.length === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
            No exceptions yet.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Tooltip
                contentStyle={{
                  background: "var(--popover)",
                  border: "1px solid var(--border)",
                  borderRadius: 8,
                  fontSize: 12,
                }}
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Pie
                data={safe}
                dataKey="count"
                nameKey="type"
                innerRadius={50}
                outerRadius={90}
                paddingAngle={2}
              >
                {safe.map((_, i) => (
                  <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
                ))}
              </Pie>
            </PieChart>
          </ResponsiveContainer>
        )}
      </CardContent>
    </Card>
  );
}
