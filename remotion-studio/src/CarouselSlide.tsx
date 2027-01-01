import React from "react";
import { AbsoluteFill } from "remotion";
import { SERIES } from "./slidesData";

export interface SlideProps {
  seriesIndex: number;
  slideIndex: number;
}

export const CarouselSlide: React.FC<SlideProps> = ({ seriesIndex = 0, slideIndex = 0 }) => {
  const series = SERIES[seriesIndex] || SERIES[0];
  const slide = series.slides[slideIndex] || series.slides[0];
  const total = series.slides.length;
  const isCover = slideIndex === 0;
  const isLast = slideIndex === total - 1;

  const renderTitle = () => {
    if (!slide.highlight || !slide.title.includes(slide.highlight)) {
      return slide.title;
    }
    const parts = slide.title.split(slide.highlight);
    return (
      <>
        {parts[0]}
        <span
          style={{
            background: `linear-gradient(135deg, #FFFFFF 0%, ${series.accent} 100%)`,
            WebkitBackgroundClip: "text",
            WebkitTextFillColor: "transparent",
          }}
        >
          {slide.highlight}
        </span>
        {parts[1]}
      </>
    );
  };

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#06060B",
        fontFamily: "'Plus Jakarta Sans', 'Segoe UI', system-ui, sans-serif",
        color: "#F8FAFC",
        overflow: "hidden",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        padding: "76px 80px 68px 80px",
      }}
    >
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
      `}</style>

      {/* Radial Mesh Glows */}
      <div
        style={{
          position: "absolute",
          top: -220,
          right: -180,
          width: 780,
          height: 780,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${series.accentGlow} 0%, rgba(79,70,229,0.14) 45%, transparent 72%)`,
          filter: "blur(40px)",
          pointerEvents: "none",
        }}
      />
      <div
        style={{
          position: "absolute",
          bottom: -260,
          left: -200,
          width: 720,
          height: 720,
          borderRadius: "50%",
          background: `radial-gradient(circle, rgba(99,102,241,0.22) 0%, transparent 70%)`,
          filter: "blur(50px)",
          pointerEvents: "none",
        }}
      />

      {/* Architectural Grid Overlay */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.03) 1px, transparent 1px)",
          backgroundSize: "54px 54px",
          maskImage: "radial-gradient(circle at 50% 45%, black 35%, transparent 90%)",
          WebkitMaskImage: "radial-gradient(circle at 50% 45%, black 35%, transparent 90%)",
          pointerEvents: "none",
        }}
      />

      {/* Top Bar */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", zIndex: 2 }}>
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 12,
            padding: "12px 24px",
            borderRadius: 999,
            background: "rgba(168, 85, 247, 0.12)",
            border: "1px solid rgba(168, 85, 247, 0.35)",
            fontSize: 22,
            fontWeight: 700,
            letterSpacing: "0.1em",
            color: "#E9D5FF",
          }}
        >
          <span
            style={{
              width: 10,
              height: 10,
              borderRadius: "50%",
              backgroundColor: series.accent,
              boxShadow: `0 0 14px ${series.accent}`,
            }}
          />
          {slide.tag}
        </div>

        <div
          style={{
            fontSize: 24,
            fontWeight: 600,
            color: "rgba(248,250,252,0.5)",
            letterSpacing: "0.08em",
          }}
        >
          {String(slideIndex + 1).padStart(2, "0")} / {String(total).padStart(2, "0")}
        </div>
      </div>

      {/* Main Content */}
      <div style={{ zIndex: 2, display: "flex", flexDirection: "column", gap: 38, marginTop: -10 }}>
        <h1
          style={{
            margin: 0,
            fontSize: isCover ? 74 : 62,
            lineHeight: 1.12,
            fontWeight: 800,
            letterSpacing: "-0.03em",
            color: "#FFFFFF",
          }}
        >
          {renderTitle()}
        </h1>

        {slide.subtitle && (
          <p
            style={{
              margin: 0,
              fontSize: 34,
              lineHeight: 1.48,
              fontWeight: 400,
              color: "#CBD5E1",
            }}
          >
            {slide.subtitle}
          </p>
        )}

        {slide.cards && (
          <div style={{ display: "flex", flexDirection: "column", gap: 24, marginTop: 8 }}>
            {slide.cards.map((c, i) => (
              <div
                key={i}
                style={{
                  padding: "32px 36px",
                  borderRadius: 24,
                  background: c.accent
                    ? "linear-gradient(135deg, rgba(168,85,247,0.16) 0%, rgba(79,70,229,0.10) 100%)"
                    : "rgba(255,255,255,0.04)",
                  border: c.accent
                    ? "1px solid rgba(168,85,247,0.45)"
                    : "1px solid rgba(255,255,255,0.09)",
                  backdropFilter: "blur(16px)",
                }}
              >
                <div
                  style={{
                    fontSize: 20,
                    fontWeight: 700,
                    letterSpacing: "0.12em",
                    color: c.accent ? "#D8B4FE" : "#94A3B8",
                    marginBottom: 12,
                  }}
                >
                  {c.label}
                </div>
                <div style={{ fontSize: 32, lineHeight: 1.38, fontWeight: 500, color: "#F8FAFC" }}>
                  {c.value}
                </div>
              </div>
            ))}
          </div>
        )}

        {slide.bullets && (
          <div style={{ display: "flex", flexDirection: "column", gap: 22, marginTop: 8 }}>
            {slide.bullets.map((b, i) => (
              <div
                key={i}
                style={{
                  display: "flex",
                  alignItems: "flex-start",
                  gap: 22,
                  padding: "26px 32px",
                  borderRadius: 22,
                  background: "rgba(255,255,255,0.035)",
                  border: "1px solid rgba(255,255,255,0.08)",
                }}
              >
                <div
                  style={{
                    minWidth: 38,
                    height: 38,
                    borderRadius: 12,
                    background: "rgba(168,85,247,0.18)",
                    border: "1px solid rgba(168,85,247,0.4)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    color: "#E9D5FF",
                    fontSize: 20,
                    fontWeight: 800,
                    marginTop: 4,
                  }}
                >
                  {i + 1}
                </div>
                <div style={{ fontSize: 31, lineHeight: 1.38, color: "#E2E8F0", fontWeight: 500 }}>
                  {b}
                </div>
              </div>
            ))}
          </div>
        )}

        {slide.metric && (
          <div
            style={{
              marginTop: 12,
              padding: "30px 36px",
              borderRadius: 24,
              background: "linear-gradient(135deg, rgba(168,85,247,0.15) 0%, rgba(15,23,42,0.6) 100%)",
              border: "1px solid rgba(168,85,247,0.35)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
            }}
          >
            <div style={{ fontSize: 44, fontWeight: 800, color: "#FFFFFF", letterSpacing: "-0.02em" }}>
              {slide.metric.value}
            </div>
            <div style={{ fontSize: 25, fontWeight: 500, color: "#CBD5E1", textAlign: "right", maxWidth: "60%" }}>
              {slide.metric.label}
            </div>
          </div>
        )}
      </div>

      {/* Footer & Progress */}
      <div style={{ zIndex: 2, display: "flex", flexDirection: "column", gap: 26 }}>
        <div style={{ display: "flex", gap: 10 }}>
          {Array.from({ length: total }).map((_, i) => (
            <div
              key={i}
              style={{
                flex: 1,
                height: 6,
                borderRadius: 99,
                background:
                  i <= slideIndex
                    ? `linear-gradient(90deg, ${series.accent}, #6366F1)`
                    : "rgba(255,255,255,0.12)",
              }}
            />
          ))}
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ fontSize: 26, fontWeight: 600, color: isLast ? "#D8B4FE" : "#94A3B8" }}>
            {slide.footer}
          </div>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 14,
              fontSize: 24,
              fontWeight: 700,
              color: "#FFFFFF",
              letterSpacing: "0.06em",
            }}
          >
            <span>VELRIX AI</span>
            {!isLast && (
              <span
                style={{
                  width: 46,
                  height: 46,
                  borderRadius: "50%",
                  background: "rgba(168,85,247,0.2)",
                  border: "1px solid rgba(168,85,247,0.5)",
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  color: "#E9D5FF",
                  fontSize: 24,
                }}
              >
                {"\u2192"}
              </span>
            )}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};