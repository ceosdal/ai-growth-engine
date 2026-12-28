import React from "react";
import { Composition } from "remotion";
import { VelrixSeries } from "./VelrixSeries";
import episodeData from "./episode_data.json";

export const RemotionRoot: React.FC = () => {
  const totalFrames = (episodeData.acts as { durationFrames: number }[]).reduce(
    (acc, a) => acc + a.durationFrames,
    0
  );
  return (
    <Composition
      id="VelrixSeries"
      component={VelrixSeries}
      durationInFrames={Math.max(90, totalFrames)}
      fps={30}
      width={1080}
      height={1920}
    />
  );
};