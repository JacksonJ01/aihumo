import type { Metadata } from "next";
import { FileJson2, Film, ShieldCheck } from "lucide-react";

import { AppPage, PageHero, StatCard } from "@/components/app/page-primitives";

import AnnotationStudio from "./annotation-studio";

export const metadata: Metadata = {
  title: "Workout Annotation Studio · AIHM",
  description: "Workout annotation with imported or estimated frame clocks.",
};

export default function WorkoutAnnotationPage() {
  return (
    <AppPage>
      <PageHero
        eyebrow="Workout annotation"
        title="Turn workout footage into structured training data."
        description="Load a video locally from desktop or phone, mark activity, sets, repetitions, phases, and form intervals, then export portable AIHuMo annotation JSON or save a private cloud draft."
        actions={[
          { href: "/annotation-hub", label: "Back to annotation hub", secondary: true },
          { href: "/workouts", label: "Workout studio" },
        ]}
        aside={
          <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-1">
            <StatCard label="Video privacy" value="Private" detail="Local by default; explicit uploads are owner-only." icon={ShieldCheck} />
            <StatCard label="Annotation format" value="JSON" detail="Portable AIHuMo annotation sessions." icon={FileJson2} />
            <StatCard label="Navigation" value="Frame-level" detail="Keyboard and jump controls stay precise." icon={Film} />
          </div>
        }
      />
      <AnnotationStudio />
    </AppPage>
  );
}
