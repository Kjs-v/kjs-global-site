// The new website look: one page section (a block in the Website builder): an optional eyebrow and title, then
// its content, inside the shared page width.
import type { ReactNode } from 'react';
import Container from './Container';
import Eyebrow from './Eyebrow';

type Props = {
  children: ReactNode;
  id?: string;
  eyebrow?: string;
  title?: string;
  /** Extra things next to the title (e.g. a "Show all" link or carousel buttons) */
  aside?: ReactNode;
  className?: string;
};

export default function Section({ children, id, eyebrow, title, aside, className = '' }: Props) {
  return (
    <section id={id} className={`py-12 md:py-16 ${className}`} aria-labelledby={title && id ? `${id}-title` : undefined}>
      <Container>
        {(eyebrow || title || aside) && (
          <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
            <div>
              {eyebrow && <Eyebrow>{eyebrow}</Eyebrow>}
              {title && <h2 id={id ? `${id}-title` : undefined} className="mt-2 text-3xl font-extrabold text-site-navy md:text-5xl">{title}</h2>}
            </div>
            {aside}
          </div>
        )}
        {children}
      </Container>
    </section>
  );
}
