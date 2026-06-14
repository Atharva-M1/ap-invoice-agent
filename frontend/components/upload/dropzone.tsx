"use client";

import { FileText, UploadCloud } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function Dropzone({
  onFile,
  busy,
  filename,
}: {
  onFile: (file: File) => void;
  busy?: boolean;
  filename?: string | null;
}) {
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const pick = (files: FileList | null) => {
    const f = files?.[0];
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".pdf")) return;
    onFile(f);
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDrag(true);
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        pick(e.dataTransfer.files);
      }}
      className={cn(
        "flex flex-col items-center justify-center gap-4 rounded-xl border-2 border-dashed p-12 text-center transition-colors",
        drag ? "border-primary/60 bg-primary/5" : "border-border bg-card/30",
      )}
    >
      <div className="rounded-full bg-primary/10 p-4 text-primary">
        <UploadCloud className="h-8 w-8" />
      </div>
      <div>
        <div className="text-base font-medium">Drop a PDF invoice here</div>
        <div className="mt-1 text-sm text-muted-foreground">
          or click to choose a file from your computer
        </div>
      </div>
      <input
        ref={input}
        type="file"
        accept="application/pdf"
        className="hidden"
        onChange={(e) => pick(e.target.files)}
      />
      <Button onClick={() => input.current?.click()} disabled={busy}>
        {busy ? "Uploading…" : "Choose PDF"}
      </Button>
      {filename ? (
        <div className="mt-2 inline-flex items-center gap-2 text-sm text-muted-foreground">
          <FileText className="h-4 w-4" />
          {filename}
        </div>
      ) : null}
    </div>
  );
}
