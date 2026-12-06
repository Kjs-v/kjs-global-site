// Fonts for the Mailing screens only (next/font: built into Next.js, files are self-hosted, nothing extra to install).
import { Inter, Plus_Jakarta_Sans } from "next/font/google";

export const bodyFont = Inter({ subsets: ["latin"], variable: "--mail-f-body", display: "swap" });
export const headFont = Plus_Jakarta_Sans({ subsets: ["latin"], weight: ["600", "700"], variable: "--mail-f-head", display: "swap" });
