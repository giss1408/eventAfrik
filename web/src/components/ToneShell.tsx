import type { ReactNode } from "react";
import { display, sans, serif } from "@/lib/fonts";
import { templateOf } from "@/lib/templates";
import type { Tone } from "@/lib/types";

/** Everything below a tone shell takes its colours, type and motion from the tone (see globals.css). */
export function ToneShell({ tone, card, children }: { tone: Tone; card?: string; children: ReactNode }) {
  const fonts = tone === "joyful" ? `${display.variable} ${sans.variable}` : `${serif.variable}`;
  return (
    <div className={`tone ${fonts}`} data-tone={tone} data-card={templateOf(card, tone).key}>
      {children}
    </div>
  );
}
