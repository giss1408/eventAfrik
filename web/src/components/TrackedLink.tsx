"use client";

import type { AnchorHTMLAttributes, ReactNode } from "react";
import { trackClickAction } from "@/app/actions";

/** A link that tells the organizer it was tapped (only on a personal invitation: no token, no counting). Never slows the tap down. */
export function TrackedLink({ token, track, children, ...rest }: { token?: string; track: "rsvp" | "gift" | "map" | "calendar"; children: ReactNode } & AnchorHTMLAttributes<HTMLAnchorElement>) {
  return (
    <a {...rest} onClick={(e) => { rest.onClick?.(e); if (token) void trackClickAction(token, track); }}>
      {children}
    </a>
  );
}
