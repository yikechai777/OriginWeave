import type { CSSProperties } from "react";

const identityTiles = [[0, 0], [1, 0], [3, 0], [1, 1], [2, 1], [3, 1], [0, 2], [1, 2], [2, 2], [2, 3], [3, 3]];
const moduleOffsets = [-10, -1, -23, -17, -27];
const feedPositions = [98, 150, 202];

export function WorkflowGraphic({ step }: { step: number }) {
  return (
    <svg className="workflow-graphic" viewBox="0 0 560 320" aria-hidden="true" fill="none" data-step={step}
      style={{ "--core-offset": moduleOffsets[step] + "px" } as CSSProperties}>
      <path className="workflow-registration" d="M56 40h-16v16m464-16h16v16M40 264v16h16m448 0h16v-16M56 160h448" />
      <g className="workflow-layer-back">
        <path d="M197 141h144v115H197z" />
        <path d="M208 230h45m-45 10h70" />
      </g>
      <g className="workflow-layer-data">
        <path d="M197 114h144v115H197z" />
        <path d="M209 200h86m-86 11h67" />
      </g>
      <g className="workflow-feeds" opacity={step === 1 ? 1 : 0}>
        {feedPositions.map((y, index) => <g key={y}>
          <path className="workflow-route" pathLength="1" strokeDashoffset={step === 1 ? 0 : 1}
            d={`M133 ${y}h38l26 ${150 - y}h18`} />
          <rect x="75" y={y - 15} width="58" height="30" className="workflow-paper" />
          <path d={`M85 ${y - 3}h34m-34 7h23`} />
          <rect x="128" y={y - 3} width="6" height="6" className="workflow-ink" style={{ transitionDelay: index * 45 + "ms" }} />
        </g>)}
      </g>
      <g className="workflow-core">
        <path className="workflow-core-depth" d="m343 103 9 8v113l-9 8H197l-9-8 9-7h146z" />
        <path className="workflow-core-face" d="M188 97h155v127H188z" />
        <path className="workflow-core-mark" d="M282 117h47m-47 9h34m-34 61h47m-47 8h29M201 211h128" />
        {identityTiles.map(([x, y], i) => <rect key={i} className={`workflow-piece ${i % 3 === 0 ? "workflow-ink" : ""}`}
          x={204 + x * 17} y={117 + y * 17} width="14" height="14"
          style={{ "--tile-x": ((x - 1.5) * 21) + "px", "--tile-y": ((y - 1.5) * 15) + "px", animationDelay: i * 25 + "ms" } as CSSProperties} />)}
      </g>
      <g className="workflow-input" opacity={step === 0 ? 1 : 0}>
        <path className="workflow-route" pathLength="1" d="M116 160h72" strokeDashoffset={step === 0 ? 0 : 1} />
        <rect className="workflow-paper" x="86" y="144" width="30" height="32" />
        <path d="M93 152h16m-16 8h16m-16 8h10" />
      </g>
      <g className="workflow-access" opacity={step === 3 ? 1 : 0}>
        <path className="workflow-route" pathLength="1" d="M343 149h62m-13-8 8 8-8 8" strokeDashoffset={step === 3 ? 0 : 1} />
        <rect className="workflow-paper" x="405" y="92" width="67" height="115" />
        <path className="workflow-ink" d="M417 117h17v17h-17zm24 0h17v17h-17zm-24 24h17v17h-17zm26 0h15v8h-8v9h-7z" />
        <path d="M430 185h17" />
      </g>
      <g className="workflow-verification" opacity={step === 4 ? 1 : 0}>
        <path className="workflow-route" pathLength="1" d="M343 122h49v-38h31m-31 38v55h31" strokeDashoffset={step === 4 ? 0 : 1} />
        <path className="workflow-paper" d="m423 84 26-23 26 23-26 23zM423 149h56v54h-56z" />
        <path d="M442 78h14v12h-14zm-10 83h38m-38 8h31m-31 8h23m-23 8h38" />
      </g>
    </svg>
  );
}
