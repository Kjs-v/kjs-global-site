'use client';
// Leads: the one list of buyers and imported records (13 Dec 2026). The menu's Leads link opens it; the old lead
// pages (Contacts, Koko, Internal, All Enquiries, All leads) send people here.
import { Suspense } from 'react';
import Loading from '@/shared/ui/Loading';
import LeadsPage from '@/features/leadsHub/LeadsPage';

// useSearchParams (the filters in the address) needs a Suspense boundary
export default function Leads() {
  return <Suspense fallback={<Loading />}><LeadsPage /></Suspense>;
}
