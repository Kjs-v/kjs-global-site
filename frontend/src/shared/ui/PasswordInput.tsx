'use client';
// A password box with an eye button at its right end: click to see what you typed, click again to hide it.
// Takes every normal <input> setting (id, name, required, minLength, autoComplete...), so it swaps in for one.
import { useState, type InputHTMLAttributes } from 'react';
import { Icon } from './icons';
import { passwordView } from '@/shared/lib/password-toggle';

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'type'>;

export default function PasswordInput({ className = 'input', ...rest }: Props) {
  const [shown, setShown] = useState(false);
  const view = passwordView(shown);
  return (
    <div className="relative">
      <input {...rest} type={view.type} className={`${className} pr-11`} />
      {/* type="button": clicking the eye must never submit the form */}
      <button type="button" onClick={() => setShown((s) => !s)} aria-label={view.label} title={view.label}
        className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-lg text-slate-500 hover:text-slate-900">
        <Icon name={view.icon} />
      </button>
    </div>
  );
}
