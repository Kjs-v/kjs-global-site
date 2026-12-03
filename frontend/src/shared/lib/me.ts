'use client';
// Who is signed in to the staff portal. The portal frame (shells/portal/PortalShell) provides it; any part of a
// portal page reads it with useMe(). Kept here, not in the frame, so features never import the frame.
import { createContext, useContext } from 'react';
import type { Me } from './api';

export const MeContext = createContext<Me | null>(null);
export const useMe = () => useContext(MeContext)!;
