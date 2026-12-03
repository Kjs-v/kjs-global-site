import { JsonLd, organizationLd } from '@/shells/site/JsonLd';
import { KokoChatWidget } from '@/features/koko';
import NewHeader from '@/shells/site/NewHeader';
import NewFooter from '@/shells/site/NewFooter';
import FloatingButtons from '@/shells/site/FloatingButtons';
import { SiteTracker, insightsConfig } from '@/features/site-insights';
import { themeScript } from '@/shells/site/theme';
import '@/shells/site/tokens.css'; // the website's colours and fonts, only inside .site-new
import { features, serverGet, siteUi, SITE_UI_FALLBACK } from '@/shared/lib/api';
import { type Category, rangeText } from '@/features/catalogue';

export default async function PublicLayout({ children }: { children: React.ReactNode }) {
  // on/off switches from config/features.ini; the categories shown (Admin > Products) for the range in words;
  // the Website insights tracker settings (config/site_insights.ini)
  const [f, categories, insights, ui] = await Promise.all([
    features(), serverGet<Category[]>('/public/categories').catch(() => null), insightsConfig(), siteUi(),
  ]);
  const range = rangeText(categories);
  // Soft pulsing ring around the Ask Koko and WhatsApp buttons (config/site_ui.ini)
  const glow = ui.enabled && ui.glow ? ui.glow_seconds : null;
  // ☀/☾ dark website (site_ui.ini theme_toggle). Off: the site is always light, whatever was chosen before.
  const themed = ui.enabled && ui.theme_toggle;
  return (
    // site-shell: the website's own box. Dark-mode colours apply only inside it, never to the portal.
    // site-new: the website's tokens (shells/site/tokens.css) apply only inside this box (since go-live, D10, the only
    // look; the name stays, every website style is scoped to it, so the portal is never touched).
    <div className="site-shell site-new min-h-screen">
      {/* Before anything paints: the remembered theme, so a dark-mode visitor never sees a white flash */}
      <script dangerouslySetInnerHTML={{ __html: themed ? themeScript(ui.dark_follows_system) : "document.documentElement.classList.remove('dark')" }} />
      <JsonLd data={organizationLd(range)} />
      <NewHeader theme={themed ? { followSystem: ui.dark_follows_system } : null} />
      <main className="site-public min-h-[60vh]">{children}</main>
      <NewFooter range={range} showPartners={f.partners !== false} />
      <FloatingButtons whatsapp={!!f.whatsapp_button} afterPx={ui.whatsapp_after_px ?? SITE_UI_FALLBACK.whatsapp_after_px ?? 0} glowSeconds={glow} />
      {f.koko && <KokoChatWidget glowSeconds={glow} />}
      <SiteTracker config={insights} />
    </div>
  );
}
