import React from "react";
import {
  AbsoluteFill,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import episodeData from "./episode_data.json";

type Act = {
  stage: string;
  clip: string;
  badge: string;
  text: string;
  durationFrames: number;
};

const KineticCaption: React.FC<{ text: string; stage: string; badge: string }> = ({
  text,
  stage,
  badge,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const words = text.split(" ");
  const framesPerWord = Math.max(4, Math.floor(55 / Math.max(1, words.length)));
  const activeWordIdx = Math.min(words.length - 1, Math.floor(frame / framesPerWord));

  const badgeSpring = spring({ frame, fps, config: { damping: 14, stiffness: 180 } });
  const accent =
    stage === "03_velrix" ? "#C084FC" : stage === "01_kriz" ? "#FDE047" : "#FFFFFF";

  return (
    <AbsoluteFill
      style={{
        justifyContent: "flex-end",
        alignItems: "center",
        paddingBottom: 340,
        paddingLeft: 64,
        paddingRight: 64,
        background:
          "linear-gradient(180deg, rgba(0,0,0,0) 52%, rgba(5,2,14,0.82) 100%)",
      }}
    >
      <div
        style={{
          transform: `scale(${badgeSpring})`,
          marginBottom: 26,
          padding: "10px 26px",
          borderRadius: 999,
          backgroundColor:
            stage === "03_velrix"
              ? "rgba(109, 40, 217, 0.88)"
              : stage === "01_kriz"
              ? "rgba(185, 28, 28, 0.88)"
              : "rgba(15, 23, 42, 0.82)",
          border: "2px solid rgba(255,255,255,0.22)",
          color: "#FFFFFF",
          fontFamily: "Inter, Segoe UI, Arial, sans-serif",
          fontWeight: 800,
          fontSize: 28,
          letterSpacing: 1.4,
          textTransform: "uppercase",
          boxShadow: "0 10px 30px rgba(0,0,0,0.45)",
        }}
      >
        {badge}
      </div>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: "12px 18px",
          maxWidth: 940,
        }}
      >
        {words.map((word, idx) => {
          const wordStart = idx * framesPerWord;
          const pop = spring({
            frame: Math.max(0, frame - wordStart),
            fps,
            config: { damping: 12, stiffness: 240 },
          });
          const isActive = idx === activeWordIdx;
          const scale = isActive ? interpolate(pop, [0, 1], [0.85, 1.12]) : 1;

          return (
            <span
              key={idx}
              style={{
                display: "inline-block",
                transform: `scale(${scale})`,
                opacity: frame >= wordStart - 2 ? 1 : 0.25,
                color: isActive ? accent : "#FFFFFF",
                fontFamily: "Inter, Segoe UI, Arial, sans-serif",
                fontWeight: 900,
                fontSize: 64,
                lineHeight: 1.15,
                textTransform: "uppercase",
                textShadow: isActive
                  ? `0 6px 24px ${accent}88, 0 4px 12px rgba(0,0,0,0.95)`
                  : "0 4px 14px rgba(0,0,0,0.95)",
              }}
            >
              {word}
            </span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

const SceneAct: React.FC<{ act: Act }> = ({ act }) => {
  const frame = useCurrentFrame();
  const zoom = interpolate(frame, [0, act.durationFrames], [1.02, 1.1], {
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ backgroundColor: "#06030C", overflow: "hidden" }}>
      <OffthreadVideo
        src={staticFile(`clips/${act.clip}`)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          transform: `scale(${zoom})`,
        }}
      />
      <KineticCaption text={act.text} stage={act.stage} badge={act.badge} />
    </AbsoluteFill>
  );
};

export const VelrixSeries: React.FC = () => {
  let offset = 0;
  const acts = episodeData.acts as Act[];

  return (
    <AbsoluteFill style={{ backgroundColor: "#06030C" }}>
      {acts.map((act, i) => {
        const from = offset;
        offset += act.durationFrames;
        return (
          <Sequence key={i} from={from} durationInFrames={act.durationFrames}>
            <SceneAct act={act} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};