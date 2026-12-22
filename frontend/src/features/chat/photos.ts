'use client';
// KJS Chat: whose round icon shows a photo (GET /chat/photos: {user id: photo file id}).
// Asked once per page load and shared by every icon, so a long chat sends one request, not one per person.
// A failed answer just means initials everywhere (the chat works without photos); the next page load asks again.
import { useEffect, useState } from 'react';
import { api } from '@/shared/lib/api';

type Photos = Record<number, number>;
let asked: Promise<Photos> | null = null;

function load(): Promise<Photos> {
  asked ??= api<{ photos: Record<string, number> }>('/chat/photos')
    .then((d) => Object.fromEntries(Object.entries(d.photos).map(([id, f]) => [Number(id), f])))
    .catch(() => {
      asked = null;
      return {};
    });
  return asked;
}

/** The photo file id of this person, or null (no photo, not loaded yet, or id 0 = the KJS Bot). */
export function usePhotoId(userId: number): number | null {
  const [photos, setPhotos] = useState<Photos | null>(null);
  useEffect(() => {
    if (!userId) return;
    let live = true;
    load().then((p) => live && setPhotos(p));
    return () => {
      live = false;
    };
  }, [userId]);
  return (userId && photos?.[userId]) || null;
}
