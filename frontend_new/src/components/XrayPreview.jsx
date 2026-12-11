
import { humanize } from "../utils/helpers";

// Backend detections use normalized bounding boxes (0-1).
// Model 1 boxes (prohibited objects) and Model 2 boxes (general cargo)
// share this format. A detection tagged model === "MODEL2" is drawn in
// amber; Model 1 boxes stay cyan, or red when prohibited.
// The backend converts YOLO's centre boxes to TOP-LEFT x/y
// (detection_service.py), so the default origin is "top-left".

function toStyle(d, origin) {
  const w = Number(d.bbox_width);
  const h = Number(d.bbox_height);

  let x = Number(d.bbox_x);
  let y = Number(d.bbox_y);

  if (origin === "center") {
    x -= w / 2;
    y -= h / 2;
  }

  const clamp = (v) => Math.min(Math.max(v, 0), 1);

  return {
    left: `${clamp(x) * 100}%`,
    top: `${clamp(y) * 100}%`,
    width: `${clamp(w) * 100}%`,
    height: `${clamp(h) * 100}%`,
  };
}

function XrayPreview({
  src,
  detections = [],
  selectedId,
  onSelect,
  origin = "top-left",
}) {
  return (
    <div className="
      overflow-hidden rounded-2xl
      border border-slate-700
      bg-[#061525]
      shadow-lg shadow-black/20
    ">
      {/* IMAGE VIEWER */}
      <div className="relative flex min-h-[240px] items-center justify-center p-3 sm:p-5">
        {src ? (
          <div className="relative mx-auto w-fit max-w-full">
            <img
              src={src}
              alt="Cargo X-ray with detected objects highlighted"
              className="
                block max-h-[520px] max-w-full
                select-none object-contain
              "
              draggable={false}
            />

            {/* DETECTION BOXES */}
            {detections.map((d) => {
              const key = d.key ?? d.id;
              const active = selectedId === key;
              const cargo = d.model === "MODEL2";
              const prohibited = !cargo && Boolean(d.is_prohibited);

              const borderColor = cargo
                ? "border-amber-400 border-dashed"
                : prohibited
                  ? "border-red-400"
                  : "border-cyan-400";

              const labelColor = cargo
                ? "bg-amber-600"
                : prohibited
                  ? "bg-red-600"
                  : "bg-cyan-600";

              return (
                <button
                  key={key}
                  type="button"
                  onClick={() =>
                    onSelect?.(active ? null : key)
                  }
                  style={toStyle(d, origin)}
                  aria-label={`${humanize(d.item_label)}, ${Math.round(
                    d.confidence * 100
                  )} percent confidence`}
                  className={`
                    absolute border-2
                    transition duration-150
                    ${borderColor}
                    ${
                      active
                        ? "bg-white/20 shadow-[0_0_0_2px_rgba(255,255,255,0.7)]"
                        : "bg-transparent hover:bg-white/10"
                    }
                  `}
                >
                  <span
                    className={`
                      absolute -top-6 left-[-2px]
                      whitespace-nowrap rounded-md
                      px-1.5 py-1
                      text-[10px] font-bold uppercase
                      tracking-wide text-white
                      shadow-md
                      ${labelColor}
                    `}
                  >
                    {cargo ? "M2 · " : d.model ? "M1 · " : ""}
                    {humanize(d.item_label)}{" "}
                    {Math.round(d.confidence * 100)}%
                  </span>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="flex flex-col items-center py-12 text-center">
            <p className="text-sm font-medium text-slate-300">
              No X-ray image available
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Upload a cargo X-ray image to view detections
            </p>
          </div>
        )}
      </div>

      {/* VIEWER FOOTER */}
      <div className="
        flex flex-wrap items-center justify-between gap-3
        border-t border-slate-700
        bg-[#0c2035]
        px-4 py-3
      ">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-sm bg-cyan-400" />
            <span className="text-xs text-slate-300">
              Model 1 object
            </span>
          </div>

          <div className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-sm bg-red-500" />
            <span className="text-xs text-slate-300">
              Prohibited object (Model 1)
            </span>
          </div>

          <div className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-sm bg-amber-400" />
            <span className="text-xs text-slate-300">
              General cargo (Model 2)
            </span>
          </div>
        </div>

        <span className="text-xs text-slate-500">
          {detections.length} detection
          {detections.length === 1 ? "" : "s"}
        </span>
      </div>
    </div>
  );
}

export default XrayPreview;
