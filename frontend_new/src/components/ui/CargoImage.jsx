
import { useFirstLoadableImage } from "../../hooks/useFirstLoadableImage";

// Maritime cargo image with graceful fallback.
function CargoImage({
  urls,
  className = "",
  overlay = "",
  children,
  label,
}) {
  const { src } = useFirstLoadableImage(urls);

  return (
    <div
      role={label ? "img" : undefined}
      aria-label={label}
      className={`
        relative isolate overflow-hidden
        bg-gradient-to-br
        from-[#061426] via-[#0c2945] to-[#075985]
        ${className}
      `}
      style={
        src
          ? {
              backgroundImage: `url("${src}")`,
              backgroundSize: "cover",
              backgroundPosition: "center",
            }
          : undefined
      }
    >
      {/* DEFAULT MARITIME OVERLAY */}
      <div
        className="
          pointer-events-none absolute inset-0
          bg-gradient-to-br
          from-[#061426]/75
          via-[#0c2945]/45
          to-[#061426]/80
        "
      />

      {/* CUSTOM OVERLAY */}
      {overlay && (
        <div
          className={`pointer-events-none absolute inset-0 ${overlay}`}
        />
      )}

      {/* CONTENT */}
      <div className="relative z-10 h-full">
        {children}
      </div>
    </div>
  );
}

export default CargoImage;
