"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useMetricsDaily } from "@/hooks/use-invoices";

export function DecisionsChart() {
  const { data, isLoading } = useMetricsDaily(30);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">Decisions over the last 30 days</CardTitle>
      </CardHeader>
      <CardContent className="h-72">
        {isLoading ? (
          <Skeleton className="h-full w-full" />
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data ?? []}>
              <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="date" stroke="var(--muted-foreground)" fontSize={11} />
              <YAxis stroke="var(--muted-foreground)" fontSize={11} allowDecimals={false} />
              <Tooltip
                contentStyle={{
                  background: "var(--popover)",
                  border: "1px solid var(--border)",
                  borderRadius: 8,
                  fontSize: 12,
                }}
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar stackId="d" dataKey="auto_approved" name="Auto-approved" fill="var(--chart-1)" />
              <Bar stackId="d" dataKey="approved" name="Approved" fill="var(--chart-5)" />
              <Bar stackId="d" dataKey="pending_review" name="Pending review" fill="var(--chart-2)" />
              <Bar stackId="d" dataKey="rejected" name="Rejected" fill="var(--chart-3)" />
              <Bar stackId="d" dataKey="failed" name="Failed" fill="var(--chart-4)" />
            </BarChart>
          </ResponsiveContainer>
        )}
      </CardContent>
    </Card>
  );
}
