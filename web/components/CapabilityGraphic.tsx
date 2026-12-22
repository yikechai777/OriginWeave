type Capability = "identity" | "traceability" | "evidence" | "circular";

export function CapabilityGraphic({ variant }: { variant: Capability }) {
  return (
    <svg className="capability-graphic" viewBox="0 0 360 176" fill="none" aria-hidden="true">
      {variant === "identity" && (
        <>
          <path className="graphic-grid" d="M66 20h228M66 64h228M66 108h228M66 152h228M92 8v156M136 8v156M180 8v156M224 8v156M268 8v156" />
          <path className="graphic-accent" d="M136 20h88v44h-44v44h-44v44H92V64h44z" />
          <path className="graphic-piece" d="M180 108h44v44h-44zM224 64h44v44h-44zM268 20h26v26h-26z" />
          <path className="graphic-line" d="M66 130h48V42h132M158 164v-34h88V87h55" />
          <circle className="graphic-port" cx="66" cy="130" r="4" />
          <circle className="graphic-port" cx="301" cy="87" r="4" />
        </>
      )}
      {variant === "traceability" && (
        <>
          <path className="graphic-grid" d="M28 34h304M28 88h304M28 142h304M52 14v148M110 14v148M180 14v148M250 14v148M308 14v148" />
          <path className="graphic-line" d="M52 34h58l70 54h70l58-54M52 88h58l70 54h70l58-54M52 142h58l70-108h70l58 108" />
          <path className="graphic-accent" d="M43 25h18v18H43zm0 54h18v18H43zm0 54h18v18H43zm127-55h20v20h-20z" />
          <path className="graphic-piece" d="M298 24h20v20h-20zm0 54h20v20h-20zm0 54h20v20h-20zM101 79h18v18h-18zm140-54h18v18h-18zm0 108h18v18h-18z" />
        </>
      )}
      {variant === "evidence" && (
        <>
          <path className="graphic-grid" d="M38 115l154 55 130-55m-284 18 123 43m59 0 102-43M72 21v103m216-100v100" />
          <path className="graphic-piece" d="M57 99l123-43 123 43-123 44zM57 73l123-43 123 43-123 44z" />
          <path className="graphic-accent" d="M57 47L180 4l123 43-123 44z" />
          <path className="graphic-line" d="M147 45l24 9 44-17M57 47v52m246-52v52m-123-8v68" />
          <circle className="graphic-port" cx="180" cy="158" r="5" />
        </>
      )}
      {variant === "circular" && (
        <>
          <path className="graphic-grid" d="M46 35h268M46 88h268M46 141h268M76 16v144M128 16v144M232 16v144M284 16v144" />
          <path className="graphic-line" d="M76 88l52-53h104l52 53-52 53H128zM180 35v106M76 88h208" />
          <path className="graphic-accent" d="M118 25h20v20h-20zm104 0h20v20h-20zm0 106h20v20h-20zm-104 0h20v20h-20z" />
          <path className="graphic-piece" d="M166 74h28v28h-28zM174 31l12 4-12 4zM186 137l-12 4 12 4zM276 88l8-10 4 9zM76 88l-8 10-4-9z" />
        </>
      )}
    </svg>
  );
}
