import { useCallback, useState } from "react";

// Wraps any api.js function with loading/error state so components
// don't have to repeat try/catch/loading boilerplate everywhere.
//
// Usage:
//   const { execute, loading, error } = useApi(uploadScan);
//   const result = await execute(shipmentId, file);
export function useApi(apiFunction) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const execute = useCallback(
    async (...args) => {
      setLoading(true);
      setError(null);
      try {
        return await apiFunction(...args);
      } catch (err) {
        setError(err.message || "Something went wrong");
        throw err;
      } finally {
        setLoading(false);
      }
    },
    [apiFunction]
  );

  return { execute, loading, error };
}
