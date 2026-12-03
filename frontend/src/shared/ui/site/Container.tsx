// The new website look: the page width and side space every section shares (16 px on phones, wider on screens).
import type { ReactNode } from 'react';

export default function Container({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`mx-auto w-full max-w-site px-4 sm:px-[4vw] ${className}`}>{children}</div>;
}
