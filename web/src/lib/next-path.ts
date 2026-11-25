/** Only ever a path of the dashboard: a `next` value can come from a link someone sent, so it never leaves the site. */
export const safeNext = (n: string | null | undefined) => (n && /^\/app(\/[A-Za-z0-9\-_/.%]*)?$/.test(n) && !n.includes("..") ? n : "/app");
