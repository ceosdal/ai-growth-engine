import React from 'react';
import {
  AbsoluteFill,
  Audio,
  interpolate,
  Sequence,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { Bot, CheckCheck, CheckCircle2, Clock, FileText, MousePointer2, Rocket, Search, ShieldCheck, Sparkles, TrendingUp, Zap } from 'lucide-react';

export interface VelrixPromoProps {
  sceneType?: 'doc_parser' | 'rag_search' | 'approval_flow' | 'chat_demo';
  theme?: 'emerald' | 'purple' | 'blue' | 'amber';
  icon?: 'sparkles' | 'zap' | 'rocket' | 'trending' | 'clock' | 'shield' | 'bot' | 'file' | 'search';
  badge?: string;
  title1?: string;
  title2?: string;
  subtitle?: string;
  bgLines?: string[];
  mockupLabel?: string;
  mockupTitle?: string;
  docName?: string;
  extracted?: { key: string; value: string }[];
  searchQuery?: string;
  searchSources?: string[];
  searchAnswer?: string;
  flowSteps?: string[];
  botName?: string;
  botStatus?: string;
  userMsg?: string;
  botReply?: string;
  ctaTitle1?: string;
  ctaTitle2?: string;
  ctaSubtitle?: string;
  ctaText?: string;
  voiceFile?: string;
  bgFile?: string;
  durationInSeconds?: number;
}

const THEMES = {
  emerald: {
    bg: '#040812', glow1: 'rgba(16,185,129,0.42)', glow2: 'rgba(56,189,248,0.34)', glow3: 'rgba(168,85,247,0.22)',
    accent: '#34D399', accent2: '#38BDF8', accent3: '#A78BFA',
    btnFrom: '#10B981', btnTo: '#0EA5E9', badgeBg: 'rgba(16,185,129,0.16)', badgeBorder: 'rgba(52,211,153,0.55)',
  },
  purple: {
    bg: '#070414', glow1: 'rgba(168,85,247,0.44)', glow2: 'rgba(236,72,153,0.34)', glow3: 'rgba(56,189,248,0.22)',
    accent: '#C084FC', accent2: '#F472B6', accent3: '#38BDF8',
    btnFrom: '#9333EA', btnTo: '#EC4899', badgeBg: 'rgba(168,85,247,0.16)', badgeBorder: 'rgba(192,132,252,0.55)',
  },
  blue: {
    bg: '#030816', glow1: 'rgba(59,130,246,0.45)', glow2: 'rgba(6,182,212,0.36)', glow3: 'rgba(129,140,248,0.24)',
    accent: '#60A5FA', accent2: '#22D3EE', accent3: '#818CF8',
    btnFrom: '#2563EB', btnTo: '#06B6D4', badgeBg: 'rgba(59,130,246,0.16)', badgeBorder: 'rgba(96,165,250,0.55)',
  },
  amber: {
    bg: '#0D0704', glow1: 'rgba(245,158,11,0.42)', glow2: 'rgba(244,63,94,0.30)', glow3: 'rgba(168,85,247,0.20)',
    accent: '#FBBF24', accent2: '#FB7185', accent3: '#C084FC',
    btnFrom: '#F59E0B', btnTo: '#E11D48', badgeBg: 'rgba(245,158,11,0.16)', badgeBorder: 'rgba(251,191,36,0.55)',
  },
};

const RenderIcon: React.FC<{ name: string; size?: number; color?: string }> = ({ name, size = 28, color }) => {
  switch (name) {
    case 'zap': return <Zap size={size} color={color} />;
    case 'rocket': return <Rocket size={size} color={color} />;
    case 'trending': return <TrendingUp size={size} color={color} />;
    case 'clock': return <Clock size={size} color={color} />;
    case 'shield': return <ShieldCheck size={size} color={color} />;
    case 'bot': return <Bot size={size} color={color} />;
    case 'file': return <FileText size={size} color={color} />;
    case 'search': return <Search size={size} color={color} />;
    default: return <Sparkles size={size} color={color} />;
  }
};

const GlassCard: React.FC<{ children: React.ReactNode; style?: React.CSSProperties; borderColor?: string }> = ({ children, style, borderColor = 'rgba(255,255,255,0.16)' }) => (
  <div
    style={{
      background: 'linear-gradient(145deg, rgba(15,23,42,0.82) 0%, rgba(15,23,42,0.58) 100%)',
      border: `1px solid ${borderColor}`,
      boxShadow: '0 44px 120px rgba(0,0,0,0.72), inset 0 1px 0 rgba(255,255,255,0.22)',
      borderRadius: 42,
      backdropFilter: 'blur(28px)',
      ...style,
    }}
  >
    {children}
  </div>
);

const BG: React.FC<{ theme: 'emerald' | 'purple' | 'blue' | 'amber'; bgLines: string[] }> = ({ theme, bgLines }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const t = THEMES[theme] || THEMES.emerald;
  const mx = Math.sin(frame / 42) * 110;
  const my = Math.cos(frame / 50) * 85;
  const scrollY = (frame * 1.15) % 900;
  const progress = Math.min(100, (frame / durationInFrames) * 100);

  return (
    <AbsoluteFill style={{ backgroundColor: t.bg, overflow: 'hidden' }}>
      {/* 3 Katmanlı Renkli Aurora Mesh */}
      <div style={{ position: 'absolute', width: 980, height: 980, borderRadius: '50%', background: `radial-gradient(circle, ${t.glow1} 0%, transparent 65%)`, top: -260 + my, left: -240 + mx, filter: 'blur(75px)' }} />
      <div style={{ position: 'absolute', width: 940, height: 940, borderRadius: '50%', background: `radial-gradient(circle, ${t.glow2} 0%, transparent 65%)`, bottom: -260 - my, right: -220 - mx, filter: 'blur(80px)' }} />
      <div style={{ position: 'absolute', width: 760, height: 760, borderRadius: '50%', background: `radial-gradient(circle, ${t.glow3} 0%, transparent 68%)`, top: 520 - my * 0.6, left: 260 - mx * 0.5, filter: 'blur(90px)' }} />

      {/* Akan Teknik Satırlar */}
      <div style={{ position: 'absolute', inset: 0, opacity: 0.065, fontFamily: 'monospace', fontSize: 22, color: t.accent2, padding: 48, transform: `translateY(-${scrollY * 0.22}px)`, lineHeight: 2.15 }}>
        {Array.from({ length: 28 }).map((_, i) => <div key={i}>{bgLines[i % bgLines.length]}</div>)}
      </div>

      {/* İnce Grid */}
      <div style={{ position: 'absolute', inset: 0, backgroundImage: 'linear-gradient(rgba(255,255,255,0.04) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.04) 1px, transparent 1px)', backgroundSize: '72px 72px', maskImage: 'radial-gradient(circle at center, black 40%, transparent 92%)' }} />

      {/* Üst İlerleme Çubuğu (Progress Bar) */}
      <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: 8, background: 'rgba(255,255,255,0.08)' }}>
        <div style={{ width: `${progress}%`, height: '100%', background: `linear-gradient(90deg, ${t.accent}, ${t.accent2}, ${t.accent3})`, boxShadow: `0 0 18px ${t.accent}` }} />
      </div>
    </AbsoluteFill>
  );
};

const SceneHook: React.FC<{ badge: string; title1: string; title2: string; subtitle: string; icon: string; t: typeof THEMES.emerald }> = ({ badge, title1, title2, subtitle, icon, t }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const b = spring({ frame, fps, config: { damping: 14, stiffness: 120 } });
  const t1 = spring({ frame: frame - 7, fps, config: { damping: 15, stiffness: 110 } });
  const t2 = spring({ frame: frame - 15, fps, config: { damping: 15, stiffness: 110 } });
  const s = spring({ frame: frame - 23, fps, config: { damping: 16, stiffness: 100 } });
  return (
    <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center', padding: '0 76px', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '16px 34px', borderRadius: 999, border: `1px solid ${t.badgeBorder}`, background: t.badgeBg, color: t.accent, fontSize: 28, fontWeight: 700, letterSpacing: 2.5, marginBottom: 48, transform: `translateY(${(1 - b) * 38}px)`, opacity: b, boxShadow: `0 0 32px ${t.glow1}` }}>
        <RenderIcon name={icon} size={28} /> {badge}
      </div>
      <h1 style={{ color: '#FFFFFF', fontSize: 96, fontWeight: 800, textAlign: 'center', lineHeight: 1.04, letterSpacing: -3.2, margin: 0, transform: `translateY(${(1 - t1) * 52}px)`, opacity: t1 }}>{title1}</h1>
      <h1 style={{ background: `linear-gradient(90deg, ${t.accent}, ${t.accent2}, ${t.accent3})`, WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent', fontSize: 96, fontWeight: 800, textAlign: 'center', lineHeight: 1.1, letterSpacing: -3.2, margin: '0 0 42px 0', transform: `translateY(${(1 - t2) * 52}px)`, opacity: t2 }}>{title2}</h1>
      <p style={{ color: 'rgba(255,255,255,0.78)', fontSize: 38, fontWeight: 500, textAlign: 'center', lineHeight: 1.42, maxWidth: 840, margin: 0, opacity: s }}>{subtitle}</p>
    </AbsoluteFill>
  );
};

const SceneDocParser: React.FC<{ label: string; title: string; docName: string; extracted: { key: string; value: string }[]; t: typeof THEMES.emerald }> = ({ label, title, docName, extracted, t }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cardIn = spring({ frame, fps, config: { damping: 14, stiffness: 100 } });
  const scanY = interpolate(frame, [10, 82], [0, 340], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  return (
    <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center', padding: '0 60px', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <div style={{ color: t.accent2, fontSize: 28, fontWeight: 700, letterSpacing: 3, marginBottom: 18 }}>{label}</div>
      <h2 style={{ color: '#FFFFFF', fontSize: 66, fontWeight: 800, textAlign: 'center', letterSpacing: -2, margin: '0 0 48px 0' }}>{title}</h2>
      <GlassCard borderColor={t.badgeBorder} style={{ width: '100%', maxWidth: 930, padding: 48, transform: `scale(${0.92 + cardIn * 0.08})` }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 32 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
            <div style={{ width: 56, height: 56, borderRadius: 16, background: `linear-gradient(135deg, ${t.accent}, ${t.accent2})`, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <FileText color="#040812" size={30} />
            </div>
            <span style={{ color: '#fff', fontSize: 30, fontWeight: 700 }}>{docName}</span>
          </div>
          <span style={{ color: t.accent, fontSize: 22, fontWeight: 700, background: t.badgeBg, border: `1px solid ${t.badgeBorder}`, padding: '10px 22px', borderRadius: 999 }}>● CANLI ANALİZ</span>
        </div>
        <div style={{ position: 'relative', background: 'rgba(2,6,23,0.88)', borderRadius: 26, border: '1px solid rgba(255,255,255,0.1)', padding: 36, overflow: 'hidden', marginBottom: 32 }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 22 }}>
            {extracted.map((row, i) => {
              const p = spring({ frame: frame - (18 + i * 16), fps, config: { damping: 14, stiffness: 120 } });
              return (
                <div key={i} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid rgba(255,255,255,0.07)', paddingBottom: 16, opacity: p, transform: `translateX(${(1 - p) * 24}px)` }}>
                  <span style={{ color: 'rgba(255,255,255,0.58)', fontSize: 26, fontFamily: 'monospace' }}>{row.key}</span>
                  <span style={{ color: i % 2 === 0 ? t.accent : t.accent2, fontSize: 30, fontWeight: 700 }}>{row.value}</span>
                </div>
              );
            })}
          </div>
          <div style={{ position: 'absolute', left: 0, right: 0, top: scanY, height: 5, background: `linear-gradient(90deg, ${t.accent}, ${t.accent2}, ${t.accent3})`, boxShadow: `0 0 32px 10px ${t.glow1}` }} />
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, color: t.accent, fontSize: 26, fontWeight: 600 }}>
          <CheckCircle2 size={28} /> Tüm veriler ERP sistemine aktarılmaya hazır
        </div>
      </GlassCard>
    </AbsoluteFill>
  );
};

const SceneRagSearch: React.FC<{ label: string; title: string; query: string; sources: string[]; answer: string; t: typeof THEMES.emerald }> = ({ label, title, query, sources, answer, t }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const typedLen = Math.floor(interpolate(frame, [5, 42], [0, query.length], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }));
  const ansIn = spring({ frame: frame - 46, fps, config: { damping: 14, stiffness: 100 } });

  return (
    <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center', padding: '0 60px', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <div style={{ color: t.accent2, fontSize: 28, fontWeight: 700, letterSpacing: 3, marginBottom: 18 }}>{label}</div>
      <h2 style={{ color: '#FFFFFF', fontSize: 66, fontWeight: 800, textAlign: 'center', letterSpacing: -2, margin: '0 0 48px 0' }}>{title}</h2>
      <GlassCard borderColor={t.badgeBorder} style={{ width: '100%', maxWidth: 930, padding: 48 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 18, background: 'rgba(2,6,23,0.9)', border: `1px solid ${t.badgeBorder}`, borderRadius: 24, padding: '26px 32px', marginBottom: 32 }}>
          <Search color={t.accent} size={34} />
          <span style={{ color: '#FFFFFF', fontSize: 32, fontWeight: 500 }}>{query.slice(0, typedLen)}<span style={{ color: t.accent }}>|</span></span>
        </div>
        <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', marginBottom: 32, opacity: ansIn }}>
          {sources.map((s, i) => (
            <div key={i} style={{ background: t.badgeBg, border: `1px solid ${t.badgeBorder}`, borderRadius: 999, padding: '10px 22px', color: t.accent, fontSize: 22, fontWeight: 600 }}>📄 {s}</div>
          ))}
        </div>
        <div style={{ background: 'rgba(255,255,255,0.06)', borderLeft: `6px solid ${t.accent}`, borderRadius: 20, padding: 32, opacity: ansIn, transform: `translateY(${(1 - ansIn) * 20}px)` }}>
          <div style={{ color: '#FFFFFF', fontSize: 32, lineHeight: 1.45, fontWeight: 500 }}>{answer}</div>
          <div style={{ color: t.accent2, fontSize: 22, fontWeight: 600, marginTop: 16 }}>● Velrix AI İç Arama • 1.2 sn • Kaynaklı Yanıt</div>
        </div>
      </GlassCard>
    </AbsoluteFill>
  );
};

const SceneApprovalFlow: React.FC<{ label: string; title: string; steps: string[]; t: typeof THEMES.emerald }> = ({ label, title, steps, t }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center', padding: '0 60px', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <div style={{ color: t.accent2, fontSize: 28, fontWeight: 700, letterSpacing: 3, marginBottom: 18 }}>{label}</div>
      <h2 style={{ color: '#FFFFFF', fontSize: 66, fontWeight: 800, textAlign: 'center', letterSpacing: -2, margin: '0 0 52px 0' }}>{title}</h2>
      <GlassCard borderColor={t.badgeBorder} style={{ width: '100%', maxWidth: 910, padding: 52, position: 'relative' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 36 }}>
          {steps.map((s, i) => {
            const p = spring({ frame: frame - i * 24, fps, config: { damping: 14, stiffness: 120 } });
            const active = frame >= i * 24 + 12;
            return (
              <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 26, background: active ? t.badgeBg : 'rgba(255,255,255,0.04)', border: `1px solid ${active ? t.badgeBorder : 'rgba(255,255,255,0.1)'}`, borderRadius: 28, padding: '32px 36px', transform: `scale(${0.92 + p * 0.08})`, opacity: p }}>
                <div style={{ minWidth: 64, height: 64, borderRadius: 18, background: active ? `linear-gradient(135deg, ${t.accent}, ${t.accent2})` : 'rgba(255,255,255,0.1)', color: active ? '#040812' : '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 900, fontSize: 30 }}>
                  {active ? <CheckCheck size={34} /> : i + 1}
                </div>
                <div style={{ color: '#FFFFFF', fontSize: 34, fontWeight: 600 }}>{s}</div>
              </div>
            );
          })}
        </div>
        <MousePointer2 size={54} color="#FFFFFF" fill={t.accent} style={{ position: 'absolute', right: 80, bottom: 48, opacity: frame > 55 ? 1 : 0 }} />
      </GlassCard>
    </AbsoluteFill>
  );
};

const SceneChatDemo: React.FC<{ label: string; title: string; botName: string; botStatus: string; userMsg: string; botReply: string; icon: string; t: typeof THEMES.emerald }> = ({ label, title, botName, botStatus, userMsg, botReply, icon, t }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cardIn = spring({ frame, fps, config: { damping: 14, stiffness: 100 } });
  const m1 = spring({ frame: frame - 14, fps, config: { damping: 14, stiffness: 120 } });
  const m2 = spring({ frame: frame - 42, fps, config: { damping: 14, stiffness: 120 } });
  return (
    <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center', padding: '0 60px', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <div style={{ color: t.accent2, fontSize: 28, fontWeight: 700, letterSpacing: 3, marginBottom: 18 }}>{label}</div>
      <h2 style={{ color: '#FFFFFF', fontSize: 66, fontWeight: 800, textAlign: 'center', letterSpacing: -2, margin: '0 0 48px 0' }}>{title}</h2>
      <GlassCard borderColor={t.badgeBorder} style={{ width: '100%', maxWidth: 910, padding: 44, transform: `scale(${0.92 + cardIn * 0.08})` }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 18, borderBottom: '1px solid rgba(255,255,255,0.08)', paddingBottom: 28, marginBottom: 32 }}>
          <div style={{ width: 60, height: 60, borderRadius: 18, background: `linear-gradient(135deg, ${t.accent}, ${t.accent2})`, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#040812' }}><RenderIcon name={icon} size={34} /></div>
          <div><div style={{ color: '#fff', fontSize: 30, fontWeight: 700 }}>{botName}</div><div style={{ color: t.accent, fontSize: 22, fontWeight: 600 }}>{botStatus}</div></div>
        </div>
        <div style={{ background: 'rgba(255,255,255,0.08)', borderRadius: 24, padding: '26px 32px', maxWidth: '84%', marginBottom: 28, opacity: m1, color: '#E2E8F0', fontSize: 32 }}>{userMsg}</div>
        <div style={{ marginLeft: 'auto', background: t.badgeBg, border: `1px solid ${t.badgeBorder}`, borderRadius: 24, padding: '26px 32px', maxWidth: '88%', opacity: m2, color: '#FFFFFF', fontSize: 31 }}>{botReply}</div>
      </GlassCard>
    </AbsoluteFill>
  );
};

const SceneCTA: React.FC<{ ctaTitle1: string; ctaTitle2: string; ctaSubtitle: string; ctaText: string; icon: string; t: typeof THEMES.emerald }> = ({ ctaTitle1, ctaTitle2, ctaSubtitle, ctaText, icon, t }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 12, stiffness: 120 } });
  const pulse = 1 + Math.sin(frame / 6) * 0.03;
  return (
    <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center', padding: '0 72px', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <h2 style={{ color: '#FFFFFF', fontSize: 88, fontWeight: 800, textAlign: 'center', lineHeight: 1.08, margin: '0 0 28px 0', transform: `scale(${0.85 + pop * 0.15})` }}>
        {ctaTitle1}<br />
        <span style={{ background: `linear-gradient(90deg, ${t.accent}, ${t.accent2}, ${t.accent3})`, WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent' }}>{ctaTitle2}</span>
      </h2>
      <p style={{ color: 'rgba(255,255,255,0.75)', fontSize: 38, textAlign: 'center', margin: '0 0 64px 0' }}>{ctaSubtitle}</p>
      <div style={{ display: 'flex', alignItems: 'center', gap: 18, padding: '34px 72px', borderRadius: 999, background: `linear-gradient(90deg, ${t.btnFrom}, ${t.btnTo})`, boxShadow: `0 24px 80px ${t.glow1}`, color: '#FFFFFF', fontSize: 44, fontWeight: 800, transform: `scale(${pop * pulse})` }}>
        <RenderIcon name={icon} size={42} color="#FFFFFF" /> {ctaText}
      </div>
    </AbsoluteFill>
  );
};

export const VelrixPromo: React.FC<VelrixPromoProps> = ({
  sceneType = 'doc_parser',
  theme = 'emerald',
  icon = 'file',
  badge = 'VELRIX AI',
  title1 = 'PDF belgeleri',
  title2 = 'saniyede işle.',
  subtitle = 'İmalat ve kurumsal ekiplerde fatura, teklif ve onay süreçlerini otonom yönet.',
  bgLines = ['[velrix.parser] confidence=99.4% status=EXTRACTED'],
  mockupLabel = 'OTONOM BELGE İŞLEME',
  mockupTitle = 'Canlı PDF Analizi',
  docName = 'tedarikci_teklif_2026.pdf',
  extracted = [
    { key: 'tedarikci', value: 'Marmara Metal A.Ş.' },
    { key: 'toplam_tutar', value: '₺184.500 + KDV' },
    { key: 'teslim_suresi', value: '7 İş Günü' },
    { key: 'onay_durumu', value: '✓ Otomatik Onaya İletildi' },
  ],
  searchQuery = 'ISO 9001 kalite kontrol prosedürü nedir?',
  searchSources = ['kalite_el_kitabi_v4.pdf', 'uretim_sop_2026.docx'],
  searchAnswer = 'Sevkiyat öncesi her parti 3 aşamalı görsel ve ölçü kontrolünden geçirilir, kayıtlar ERP sistemine işlenir.',
  flowSteps = ['Tedarikçi faturası e-postadan alındı', 'AI tutar ve kalemleri doğruladı', 'Yönetici onayı tek tıkla tamamlandı'],
  botName = 'Velrix AI Core',
  botStatus = '● 7/24 Aktif',
  userMsg = '"Bu teklifi geçen ayla karşılaştır."',
  botReply = 'Analiz tamamlandı: Bu teklif %11 daha avantajlı. Onayınız için hazır.',
  ctaTitle1 = 'Kurumsal süreçleri',
  ctaTitle2 = 'otomatize et.',
  ctaSubtitle = 'Ücretsiz canlı demo için hemen yaz.',
  ctaText = 'DM’den "DEMO" Yaz',
  voiceFile = 'voice_emerald.mp3',
  bgFile = 'bg.mp3',
}) => {
  const t = THEMES[theme] || THEMES.emerald;
  const { durationInFrames } = useVideoConfig();
  const d1 = Math.round(durationInFrames * 0.24);
  const d2 = Math.round(durationInFrames * 0.52);
  const d3 = durationInFrames - d1 - d2;

  return (
    <AbsoluteFill>
      <BG theme={theme} bgLines={bgLines} />
      <Audio src={staticFile(bgFile)} volume={0.22} />
      <Audio src={staticFile(voiceFile)} volume={1} />
      <Sequence from={0} durationInFrames={d1}>
        <SceneHook badge={badge} title1={title1} title2={title2} subtitle={subtitle} icon={icon} t={t} />
      </Sequence>
      <Sequence from={d1} durationInFrames={d2}>
        {sceneType === 'doc_parser' && <SceneDocParser label={mockupLabel} title={mockupTitle} docName={docName} extracted={extracted} t={t} />}
        {sceneType === 'rag_search' && <SceneRagSearch label={mockupLabel} title={mockupTitle} query={searchQuery} sources={searchSources} answer={searchAnswer} t={t} />}
        {sceneType === 'approval_flow' && <SceneApprovalFlow label={mockupLabel} title={mockupTitle} steps={flowSteps} t={t} />}
        {sceneType === 'chat_demo' && <SceneChatDemo label={mockupLabel} title={mockupTitle} botName={botName} botStatus={botStatus} userMsg={userMsg} botReply={botReply} icon={icon} t={t} />}
      </Sequence>
      <Sequence from={d1 + d2} durationInFrames={d3}>
        <SceneCTA ctaTitle1={ctaTitle1} ctaTitle2={ctaTitle2} ctaSubtitle={ctaSubtitle} ctaText={ctaText} icon={icon} t={t} />
      </Sequence>
    </AbsoluteFill>
  );
};
