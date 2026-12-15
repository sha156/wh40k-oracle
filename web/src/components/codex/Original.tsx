import type { ReactNode } from "react";
import { hasChinese } from "@/lib/codex-zh";

export function Original({ label, children }: { label: string; children: ReactNode }) {
  return (
    <details className="my-1 text-[12px] leading-relaxed [overflow-wrap:anywhere]">
      <summary className="w-fit cursor-pointer underline-offset-2 hover:underline">{label}</summary>
      <div className="mt-1 font-normal">{children}</div>
    </details>
  );
}

export function LocalText({ text, subject, original }: { text: string; subject: string; original?: boolean }) {
  if (original || hasChinese(text)) return <>{text}</>;
  return <Original label={`${subject}暂无译文，查看原文`}>{text}</Original>;
}
