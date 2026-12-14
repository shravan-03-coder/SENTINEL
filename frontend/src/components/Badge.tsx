import React from "react";

type EpistemicType = "OBSERVED" | "PREDICTION" | "HYPOTHETICAL";

export const EpistemicBadge: React.FC<{ type: EpistemicType; label?: string }> = ({ type, label }) => {
  const styles: Record<EpistemicType, string> = {
    OBSERVED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    PREDICTION: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    HYPOTHETICAL: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  };
  const defaults: Record<EpistemicType, string> = {
    OBSERVED: "OBSERVED FACT",
    PREDICTION: "MODEL PREDICTION",
    HYPOTHETICAL: "HYPOTHETICAL SCENARIO",
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold tracking-wider uppercase border ${styles[type]}`}>
      {label || defaults[type]}
    </span>
  );
};
