import { Composition } from "remotion";
import { VelrixPromo, VelrixPromoProps } from "./VelrixPromo";
import { VelrixSlide } from "./VelrixSlide";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="VelrixPromo"
        component={VelrixPromo}
        durationInFrames={450}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{
          durationInSeconds: 15,
        }}
        calculateMetadata={({ props }: { props: VelrixPromoProps }) => {
          const secs = props.durationInSeconds && props.durationInSeconds > 0 ? props.durationInSeconds : 15;
          return {
            durationInFrames: Math.round(secs * 30),
          };
        }}
      />
      <Composition
        id="VelrixPost"
        component={VelrixSlide}
        durationInFrames={1}
        fps={30}
        width={1080}
        height={1350}
      />
      <Composition
        id="VelrixStory"
        component={VelrixSlide}
        durationInFrames={1}
        fps={30}
        width={1080}
        height={1920}
      />
    </>
  );
};
