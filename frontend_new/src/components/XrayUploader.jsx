
import { useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  UploadCloud,
  ImageIcon,
  RefreshCw,
  Trash2,
  FileImage,
} from "lucide-react";

import {
  ACCEPTED_IMAGE_TYPES,
  MAX_XRAY_SIZE_MB,
} from "../utils/constants";

import { formatBytes } from "../utils/helpers";
import { validateXray } from "../utils/xray";

function XrayUploader({
  file,
  previewUrl,
  onSelect,
  onRemove,
  disabled = false,
}) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState(null);

  const accept = (selectedFile) => {
    const problem = validateXray(selectedFile);

    if (problem) {
      setError(problem);
      return;
    }

    setError(null);
    onSelect(selectedFile);
  };

  const onDrop = (e) => {
    e.preventDefault();
    setDragging(false);

    if (disabled) return;

    const selectedFile = e.dataTransfer.files?.[0];

    if (selectedFile) {
      accept(selectedFile);
    }
  };

  return (
    <div className="w-full">
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED_IMAGE_TYPES.join(",")}
        className="hidden"
        disabled={disabled}
        onChange={(e) => {
          const selectedFile = e.target.files?.[0];

          if (selectedFile) {
            accept(selectedFile);
          }

          // Allows selecting the same file again.
          e.target.value = "";
        }}
      />

      <AnimatePresence mode="wait">
        {file && previewUrl ? (
          // SELECTED IMAGE PREVIEW
          <motion.div
            key="preview"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            className="
              overflow-hidden rounded-2xl
              border border-slate-700
              bg-[#081a2c]
              shadow-lg shadow-black/10
            "
          >
            <div className="relative flex min-h-[220px] items-center justify-center bg-[#061525] p-4">
              <img
                src={previewUrl}
                alt="Selected cargo X-ray preview"
                className="mx-auto max-h-80 w-full object-contain"
              />

              <div className="absolute left-3 top-3 flex items-center gap-2 rounded-lg border border-cyan-400/20 bg-[#0c2035]/90 px-3 py-1.5 text-xs font-semibold text-cyan-300">
                <FileImage size={14} />
                X-ray preview
              </div>
            </div>

            <div className="
              flex flex-col justify-between gap-3
              border-t border-slate-700
              bg-[#0c2035]
              px-4 py-4
              sm:flex-row sm:items-center
            ">
              <div className="flex min-w-0 items-center gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-cyan-400/20 bg-cyan-400/10 text-cyan-400">
                  <ImageIcon size={18} />
                </div>

                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-white">
                    {file.name}
                  </p>

                  <p className="mt-0.5 text-xs text-slate-400">
                    {formatBytes(file.size)}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => inputRef.current?.click()}
                  className="
                    inline-flex items-center gap-1.5
                    rounded-lg border border-slate-600
                    bg-[#102941] px-3 py-2
                    text-xs font-semibold text-slate-200
                    transition
                    hover:border-cyan-400/40 hover:text-cyan-300
                    disabled:cursor-not-allowed disabled:opacity-50
                  "
                >
                  <RefreshCw size={13} />
                  Replace
                </button>

                <button
                  type="button"
                  disabled={disabled}
                  onClick={onRemove}
                  className="
                    inline-flex items-center gap-1.5
                    rounded-lg border border-red-400/20
                    bg-red-400/10 px-3 py-2
                    text-xs font-semibold text-red-400
                    transition hover:bg-red-400/20
                    disabled:cursor-not-allowed disabled:opacity-50
                  "
                >
                  <Trash2 size={13} />
                  Remove
                </button>
              </div>
            </div>
          </motion.div>
        ) : (
          // EMPTY UPLOAD AREA
          <motion.div
            key="drop"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
          >
            <button
              type="button"
              disabled={disabled}
              onClick={() => inputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();

                if (!disabled) {
                  setDragging(true);
                }
              }}
              onDragLeave={(e) => {
                e.preventDefault();
                setDragging(false);
              }}
              onDrop={onDrop}
              className={`
                group flex w-full flex-col items-center justify-center
                rounded-2xl border-2 border-dashed
                px-6 py-12 text-center
                transition duration-200
                disabled:cursor-not-allowed disabled:opacity-50
                ${
                  dragging
                    ? "border-cyan-300 bg-cyan-400/10 shadow-lg shadow-cyan-950/20"
                    : "border-slate-600 bg-[#081a2c] hover:border-cyan-400/60 hover:bg-[#102941]"
                }
              `}
            >
              <div className="
                flex h-16 w-16 items-center justify-center
                rounded-2xl border border-cyan-400/20
                bg-cyan-400/10 text-cyan-400
                transition duration-200
                group-hover:scale-105 group-hover:bg-cyan-400/15
              ">
                <UploadCloud size={29} />
              </div>

              <p className="mt-5 font-semibold text-white">
                Drag and drop a cargo X-ray image
              </p>

              <p className="mt-2 text-sm text-slate-400">
                or{" "}
                <span className="font-semibold text-cyan-400 group-hover:text-cyan-300">
                  browse files
                </span>
              </p>

              <div className="mt-5 rounded-lg border border-slate-700 bg-[#0c2035] px-3 py-2">
                <p className="text-xs text-slate-400">
                  JPG, PNG, WEBP or BMP
                  <span className="mx-2 text-slate-600">•</span>
                  Up to {MAX_XRAY_SIZE_MB} MB
                </p>
              </div>
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      {error && (
        <div
          role="alert"
          className="
            mt-3 rounded-xl border border-red-400/20
            bg-red-400/10 px-4 py-3
            text-sm text-red-300
          "
        >
          {error}
        </div>
      )}
    </div>
  );
}

export default XrayUploader;
