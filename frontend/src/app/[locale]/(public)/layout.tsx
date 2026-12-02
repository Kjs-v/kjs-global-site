import { ConnectPopup, HoverGrowSides, OffersTicker, SiteTopStrip, OfferDock, TalkBubble } from '@/features/website-content';
import { JsonLd, organizationLd } from '@/shells/site/JsonLd';
import { KokoChatWidget } from '@/features/koko';
import SiteFooter from '@/shells/site/SiteFooter';
import SiteHeader from '@/shells/site/SiteHeader';
import NewHeader from '@/shells/site/NewHeader';
import NewFooter from '@/shells/site/NewFooter';
import FloatingButtons from '@/shells/site/FloatingButtons';
import { SiteTracker, insightsConfig } from '@/features/site-insights';
import { themeScript } from '@/shells/site/theme';
import '@/shells/site/tokens.css'; // the new look's colours and fonts, only inside .site-new
import { WhatsAppButton } from '@/features/contact';
import { features, serverGet, siteUi, SITE_UI_FALLBACK, texts } from '@/shared/lib/api';
import { type Category, rangeText } from '@/features/catalogue';

export default async function PublicLayout({ children }: { children: React.ReactNode }) {
  // on/off switches from config/features.ini; the categories shown (Admin > Products) for the range in words;
  // the Website insights tracker settings (config/site_insights.ini)
  const [f, categories, insights, ui, t] = await Promise.all([
    features(), serverGet<Category[]>('/public/categories').catch(() => null), insightsConfig(), siteUi(), texts(),
  ]);
  // The site talks (site_ui.ini talk, offer_box): only the talk.* and offer.* texts go to the browser
  const talkTexts = Object.fromEntries(Object.entries(t).filter(([k]) => k.startsWith('talk.') || k.startsWith('offer.')));
  const range = rangeText(categories);
  // Soft pulsing ring around the Ask Koko and WhatsApp buttons (config/site_ui.ini)
  const glow = ui.enabled && ui.glow ? ui.glow_seconds : null;
  // ☀/☾ dark website (site_ui.ini theme_toggle). Off: the site is always light, whatever was chosen before.
  const themed = ui.enabled && ui.theme_toggle;
  return (
    // site-shell: the website's own box. Dark-mode colours (globals.css) apply only inside it, never to the portal.
    // site-new: the new look (site_ui.ini new_look, off until go-live). Its tokens (shells/site/tokens.css) apply
    // only inside this box, so today's website and the portal stay as they are while it is built.
    <div className={`site-shell min-h-screen${ui.new_look ? ' site-new' : ''}`}>
      {/* Before anything paints: the remembered theme, so a dark-mode visitor never sees a white flash */}
      <script dangerouslySetInnerHTML={{ __html: themed ? themeScript(ui.dark_follows_system) : "document.documentElement.classList.remove('dark')" }} />
      <JsonLd data={organizationLd(range)} />
      {ui.new_look ? (
        // The new look (D4): its own header. new_look is the look itself, not one of the extras that
        // site_ui.ini `enabled` switches off, so it doesn't depend on `enabled` (it goes at go-live anyway).
        // Its own footer and floating WhatsApp too. The old extras (top strip, ticker,
        // hover sides, Connect pop-up, talk bubbles, offer box) are not part of it (removed at go-live, 6.5).
        <>
          <NewHeader theme={themed ? { followSystem: ui.dark_follows_system } : null} />
          <main className="site-public min-h-[60vh]">{children}</main>
          <NewFooter range={range} showPartners={f.partners !== false} />
          <FloatingButtons whatsapp={!!f.whatsapp_button} afterPx={ui.whatsapp_after_px ?? SITE_UI_FALLBACK.whatsapp_after_px ?? 0} glowSeconds={glow} />
          {f.koko && <KokoChatWidget glowSeconds={glow} />}
          <SiteTracker config={insights} />
        </>
      ) : (
        <>
      {ui.enabled && ui.top_strip && <SiteTopStrip />}
      {f.offers_ticker && <OffersTicker />}
      <SiteHeader showPartners={f.partners} showPrivateLabel theme={themed ? { followSystem: ui.dark_follows_system } : null} />
      <main className="site-public min-h-[60vh]">{children}</main>
      <SiteFooter range={range} />
      <HoverGrowSides />
      {f.whatsapp_button && <WhatsAppButton glowSeconds={glow} />}
      {f.koko && <KokoChatWidget glowSeconds={glow} />}
      {/* On unless switched off (an older API without the switch still shows it) */}
      {f.connect_popup !== false && <ConnectPopup />}
      <SiteTracker config={insights} />
      <TalkBubble texts={talkTexts} ui={ui} />
      <OfferDock texts={talkTexts} ui={ui} />
        </>
      )}
    </div>
  );
}
