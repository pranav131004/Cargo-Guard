import { ACCEPTED_IMAGE_TYPES, MAX_XRAY_SIZE_MB } from "./constants";
import { formatBytes } from "./helpers";

// Validates the selected X-ray file. Returns an error message or null.
export function validateXray(file) {
  if (!file) return "No file selected.";
  if (!ACCEPTED_IMAGE_TYPES.includes(file.type)) {
    return "Unsupported file type. Please upload a JPG, PNG, WEBP or BMP image.";
  }
  if (file.size > MAX_XRAY_SIZE_MB * 1024 * 1024) {
    return `File is too large (${formatBytes(file.size)}). Maximum size is ${MAX_XRAY_SIZE_MB} MB.`;
  }
  return null;
}
