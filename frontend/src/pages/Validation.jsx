import EmbeddedValidationSection from "../components/EmbeddedValidationSection";

/**
 * Dedicated route view consolidated onto EmbeddedValidationSection so the
 * frontend maintains a single live API-driven evaluation implementation.
 */
export default function Validation({ backendUrl = "" }) {
  return (
    <div className="max-w-7xl mx-auto px-4 pb-10">
      <EmbeddedValidationSection backendUrl={backendUrl} />
    </div>
  );
}
