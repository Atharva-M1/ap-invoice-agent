"use client";

import {
  FileText,
  Inbox,
  LayoutDashboard,
  Upload,
  Workflow,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const links = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/upload", label: "Upload", icon: Upload },
  { href: "/invoices", label: "Invoices", icon: FileText },
  { href: "/queue", label: "Review queue", icon: Inbox },
];

export function Sidebar() {
  const pathname = usePathname();
  return (
    <aside className="flex h-screen w-60 shrink-0 flex-col border-r border-border/50 bg-card/30">
      <div className="flex h-16 items-center gap-2 border-b border-border/50 px-5">
        <Workflow className="h-5 w-5 text-primary" />
        <div className="leading-tight">
          <div className="text-sm font-semibold">AP Agent</div>
          <div className="text-xs text-muted-foreground">Invoice automation</div>
        </div>
      </div>
      <nav className="flex flex-1 flex-col gap-1 p-3">
        {links.map((link) => {
          const active =
            link.href === "/"
              ? pathname === "/"
              : pathname === link.href || pathname.startsWith(`${link.href}/`);
          const Icon = link.icon;
          return (
            <Link
              key={link.href}
              href={link.href}
              className={cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                active
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:bg-accent hover:text-foreground",
              )}
            >
              <Icon className="h-4 w-4" />
              {link.label}
            </Link>
          );
        })}
      </nav>
      <div className="border-t border-border/50 px-4 py-3 text-xs text-muted-foreground">
        v0.1.0 · local demo
      </div>
    </aside>
  );
}
