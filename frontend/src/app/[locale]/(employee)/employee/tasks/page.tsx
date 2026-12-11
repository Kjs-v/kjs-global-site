'use client';
// Leads & Task > Tasks & Track: the ticket list (it replaced the old task list). Only when the "tickets" area is on.
import { Suspense } from 'react';
import TicketList from '@/features/tickets/TicketList';
import Loading from '@/shared/ui/Loading';

// TicketList reads ?ticket= (useSearchParams), which needs a Suspense boundary
export default function TasksPage() {
  return <Suspense fallback={<Loading />}><TicketList /></Suspense>;
}
