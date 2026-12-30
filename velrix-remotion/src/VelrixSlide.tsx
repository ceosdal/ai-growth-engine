import React from 'react';
import { AbsoluteFill } from 'remotion';
import { Bot, CheckCircle2, Clock, FileText, Quote, Rocket, Search, ShieldCheck, Sparkles, TrendingUp, Zap } from 'lucide-react';

export interface VelrixSlideProps {
  layout?: 'hero' | 'checklist' | 'quote' | 'split';
  theme?: 'emerald' | 'purple' | 'blue' | 'amber';
  icon?: 'sparkles' | 'zap' | 'rocket' | 'trending' | 'clock' | 'shield' | 'bot' | 'file' | 'search';
  badge?: string;
  title?: string;
  subtitle?: string;
  bullet1?: string;
  bullet2?: string;
  bullet3?: string;
  leftTitle?: string;
  leftText?: string;
  rightTitle?: string;
  rightText?: string;
  bigNumber?: string;
  footer?: string;
  page?: string;
}

const THEMES = {
  emerald: { bg: '#05080F', glow1: 'rgba(16,185,129,0.28)', glow2: 'rgba(59,130,246,0.2)', accent: '#34D399', accent2: '#60A5FA', badgeBg: 'rgba(16,185,129,0.14)', badgeBorder: 'rgba(16,185,129,0.45)' },
  purple: { bg: '#090612', glow1: 'rgba(168,85,247,0.32)', glow2: 'rgba(236,72,153,0.2)', accent: '#C084FC', accent2: '#F472B6', badgeBg: 'rgba(168,85,247,0.14)', badgeBorder: 'rgba(192,132,252,0.45)' },
  blue: { bg: '#040914', glow1: 'rgba(59,130,246,0.32)', glow2: 'rgba(6,182,212,0.2)', accent: '#60A5FA', accent2: '#22D3EE', badgeBg: 'rgba(59,130,246,0.14)', badgeBorder: 'rgba(96,165,250,0.45)' },
  amber: { bg: '#0F0A05', glow1: 'rgba(245,158,11,0.28)', glow2: 'rgba(239,68,68,0.18)', accent: '#FBBF24', accent2: '#FB923C', badgeBg: 'rgba(245,158,11,0.14)', badgeBorder: 'rgba(251,191,36,0.45)' },
};

const RenderIcon: React.FC<{ name: string; size?: number; color?: string }> = ({ name, size = 32, color }) => {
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

export const VelrixSlide: React.FC<VelrixSlideProps> = ({
  layout = 'checklist',
  theme = 'emerald',
  icon = 'sparkles',
  badge = 'VELRIX AI',
  title = 'Başlık',
  subtitle = '',
  bullet1 = '',
  bullet2 = '',
  bullet3 = '',
  leftTitle = 'ESKİ SÜREÇ',
  leftText = 'Saatler süren manuel veri girişi ve onay bekleme.',
  rightTitle = 'VELRIX AI İLE',
  rightText = 'Saniyeler içinde otomatik belge okuma ve onay.',
  bigNumber = '%80',
  footer = 'Kaydır →',
  page = '1/3',
}) => {
  const t = THEMES[theme] || THEMES.emerald;
  const bullets = [bullet1, bullet2, bullet3].filter(Boolean);

  return (
    <AbsoluteFill style={{ backgroundColor: t.bg, fontFamily: 'Inter, system-ui, sans-serif', padding: '90px 80px', justifyContent: 'space-between', overflow: 'hidden' }}>
      <div style={{ position: 'absolute', width: 720, height: 720, borderRadius: '50%', background: `radial-gradient(circle, ${t.glow1} 0%, transparent 70%)`, top: -180, right: -150, filter: 'blur(65px)' }} />
      <div style={{ position: 'absolute', width: 650, height: 650, borderRadius: '50%', background: `radial-gradient(circle, ${t.glow2} 0%, transparent 70%)`, bottom: -180, left: -150, filter: 'blur(70px)' }} />

      {/* Üst Bar */}
      <div style={{ position: 'relative', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '14px 28px', borderRadius: 999, border: `1px solid ${t.badgeBorder}`, background: t.badgeBg, color: t.accent, fontSize: 26, fontWeight: 700, letterSpacing: 2 }}>
          <RenderIcon name={icon} size={26} /> {badge}
        </div>
        <div style={{ color: 'rgba(255,255,255,0.5)', fontSize: 28, fontWeight: 600 }}>{page}</div>
      </div>

      {/* Orta Alan: layout'a göre tamamen farklı tasarım */}
      {layout === 'hero' && (
        <div style={{ position: 'relative', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}>
          <div style={{ position: 'absolute', opacity: 0.08, transform: 'scale(6)' }}>
            <RenderIcon name={icon} size={90} color={t.accent} />
          </div>
          <div style={{ color: t.accent, fontSize: 150, fontWeight: 900, letterSpacing: -6, lineHeight: 1, marginBottom: 28 }}>{bigNumber}</div>
          <h1 style={{ color: '#FFFFFF', fontSize: 80, fontWeight: 800, lineHeight: 1.08, letterSpacing: -2.5, margin: '0 0 28px 0', maxWidth: 880 }}>{title}</h1>
          {subtitle && <p style={{ color: 'rgba(255,255,255,0.72)', fontSize: 38, lineHeight: 1.4, margin: 0, maxWidth: 800 }}>{subtitle}</p>}
        </div>
      )}

      {layout === 'quote' && (
        <div style={{ position: 'relative', background: 'rgba(15,23,42,0.68)', borderLeft: `8px solid ${t.accent}`, borderRadius: 28, padding: '64px 56px', boxShadow: '0 30px 80px rgba(0,0,0,0.45)' }}>
          <Quote size={64} color={t.accent} style={{ opacity: 0.8, marginBottom: 28 }} />
          <h1 style={{ color: '#FFFFFF', fontSize: 68, fontWeight: 800, lineHeight: 1.18, letterSpacing: -1.5, margin: '0 0 32px 0' }}>{title}</h1>
          {subtitle && <p style={{ color: t.accent2, fontSize: 34, fontWeight: 600, margin: 0 }}>{subtitle}</p>}
        </div>
      )}

      {layout === 'split' && (
        <div style={{ position: 'relative', display: 'flex', flexDirection: 'column', gap: 36 }}>
          <h1 style={{ color: '#FFFFFF', fontSize: 68, fontWeight: 800, lineHeight: 1.1, letterSpacing: -2, margin: 0 }}>{title}</h1>
          <div style={{ background: 'rgba(239,68,68,0.12)', border: '1px solid rgba(239,68,68,0.35)', borderRadius: 28, padding: '36px 40px' }}>
            <div style={{ color: '#F87171', fontSize: 26, fontWeight: 800, letterSpacing: 2, marginBottom: 14 }}>✕ {leftTitle}</div>
            <div style={{ color: '#E2E8F0', fontSize: 36, lineHeight: 1.35, fontWeight: 500 }}>{leftText}</div>
          </div>
          <div style={{ background: t.badgeBg, border: `1px solid ${t.badgeBorder}`, borderRadius: 28, padding: '36px 40px' }}>
            <div style={{ color: t.accent, fontSize: 26, fontWeight: 800, letterSpacing: 2, marginBottom: 14 }}>✓ {rightTitle}</div>
            <div style={{ color: '#FFFFFF', fontSize: 36, lineHeight: 1.35, fontWeight: 600 }}>{rightText}</div>
          </div>
        </div>
      )}

      {layout === 'checklist' && (
        <div style={{ position: 'relative' }}>
          <h1 style={{ color: '#FFFFFF', fontSize: 74, fontWeight: 800, lineHeight: 1.08, letterSpacing: -2.5, margin: '0 0 28px 0' }}>{title}</h1>
          {subtitle && <p style={{ color: 'rgba(255,255,255,0.72)', fontSize: 36, lineHeight: 1.4, margin: '0 0 38px 0' }}>{subtitle}</p>}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 22 }}>
            {bullets.map((b, i) => (
              <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 20, background: 'rgba(15,23,42,0.72)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 24, padding: '26px 32px', color: '#F8FAFC', fontSize: 34, fontWeight: 500 }}>
                <CheckCircle2 size={36} color={t.accent} style={{ flexShrink: 0 }} />
                <span>{b}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Alt Bar */}
      <div style={{ position: 'relative', display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderTop: '1px solid rgba(255,255,255,0.12)', paddingTop: 32 }}>
        <div style={{ color: 'rgba(255,255,255,0.65)', fontSize: 28, fontWeight: 700, letterSpacing: 1 }}>velrix.ai</div>
        <div style={{ color: t.accent, fontSize: 30, fontWeight: 700 }}>{footer}</div>
      </div>
    </AbsoluteFill>
  );
};
