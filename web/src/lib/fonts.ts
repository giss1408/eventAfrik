import { Hanken_Grotesk, Newsreader, Rozha_One } from "next/font/google";

// Two small families per tone, latin only (French accents are in it), swapped in without blocking the text.
export const display = Rozha_One({ weight: "400", subsets: ["latin"], display: "swap", variable: "--f-display" });
export const sans = Hanken_Grotesk({ subsets: ["latin"], display: "swap", variable: "--f-sans" });
export const serif = Newsreader({ subsets: ["latin"], display: "swap", variable: "--f-serif", preload: false });
