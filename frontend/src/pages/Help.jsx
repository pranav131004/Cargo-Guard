function Help() {
  return (
    <div>
      <h1 className="text-2xl font-bold text-slate-900 md:text-3xl">Help</h1>
      <p className="mt-1 text-sm text-slate-500 md:text-base">How to use CargoGuard.</p>

      <div className="mt-6 space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div>
          <h2 className="font-semibold text-slate-800">1. Start a new inspection</h2>
          <p className="mt-1 text-sm text-slate-600">
            Go to Analyze, enter the shipment's declared details, then upload its X-ray image.
          </p>
        </div>
        <div>
          <h2 className="font-semibold text-slate-800">2. Review the AI results</h2>
          <p className="mt-1 text-sm text-slate-600">
            The system shows detected items, a risk score, and any inconsistencies between the
            declared documents and what the scan shows.
          </p>
        </div>
        <div>
          <h2 className="font-semibold text-slate-800">3. Make the final call</h2>
          <p className="mt-1 text-sm text-slate-600">
            The AI only recommends — the customs officer always makes the final inspection
            decision.
          </p>
        </div>
      </div>
    </div>
  );
}

export default Help;
