
import { useEffect, useState } from "react";

// Tries each URL in order and returns the first image that loads.
// `failed` becomes true when all URLs fail.

export function useFirstLoadableImage(urls = []) {
  const [src, setSrc] = useState(null);
  const [failed, setFailed] = useState(false);

  const key = Array.isArray(urls) ? urls.join("|") : "";

  useEffect(() => {
    let cancelled = false;

    setSrc(null);
    setFailed(false);

    const list = key
      ? key.split("|").filter(Boolean)
      : [];

    if (list.length === 0) {
      setFailed(true);
      return;
    }

    const tryAt = (index) => {
      if (cancelled) return;

      if (index >= list.length) {
        setFailed(true);
        return;
      }

      const img = new Image();

      img.onload = () => {
        if (!cancelled) {
          setSrc(list[index]);
          setFailed(false);
        }
      };

      img.onerror = () => {
        tryAt(index + 1);
      };

      img.src = list[index];
    };

    tryAt(0);

    return () => {
      cancelled = true;
    };
  }, [key]);

  return { src, failed };
}
