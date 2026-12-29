'use client';
import { use } from 'react';
import ReadAnnouncement from '@/features/announcements/ReadAnnouncement';

// Next 15+: params arrive as a Promise; use() unwraps it in a client component.
export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <ReadAnnouncement key={id} id={id} />;
}
