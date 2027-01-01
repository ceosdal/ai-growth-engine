import React from "react";
import { Composition } from "remotion";
import { CarouselSlide } from "./CarouselSlide";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="CarouselSlide"
      component={CarouselSlide}
      durationInFrames={1}
      fps={30}
      width={1080}
      height={1350}
      defaultProps={{ seriesIndex: 0, slideIndex: 0 }}
    />
  );
};