export function Logo({ className = "" }: { className?: string }) {
  return (
    // The supplied SVG is a small local brand mark and does not need raster optimization.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      className={`logoMark ${className}`}
      src="/orchestai-logo.svg"
      alt=""
      aria-hidden="true"
    />
  );
}

export function Brand({
  onClick,
  light = false,
}: {
  onClick?: () => void;
  light?: boolean;
}) {
  return (
    <button
      type="button"
      className={`appBrand ${light ? "light" : ""}`}
      onClick={onClick}
    >
      <Logo />
      <b>OrchestAI</b>
    </button>
  );
}
