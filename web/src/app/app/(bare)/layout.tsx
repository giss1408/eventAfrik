import type { ReactNode } from "react";

/** No dashboard shell and no dashboard styles: the preview must look exactly like what a guest sees. */
export default function BareLayout({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
