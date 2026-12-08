
import { useState } from "react";
import { Ship, FileText, Package, MapPin } from "lucide-react";

import { createShipment } from "../services/api";
import { Button, Field, inputClass } from "./ui/Card";
import { InlineAlert } from "./ui/States";

// Fields match the backend ShipmentCreate schema exactly.
const EMPTY = {
  shipment_ref: "",
  importer_name: "",
  exporter_name: "",
  origin_country: "",
  destination_country: "",
  declared_category: "",
  declared_contents: "",
  declared_weight_kg: "",
  declared_value: "",
};

const toNumberOrNull = (v) => (v === "" ? null : Number(v));
const toTextOrNull = (v) => (v.trim() === "" ? null : v.trim());

function ShipmentForm({
  onCreated,
  onCancel,
  formId = "shipment-form",
}) {
  const [values, setValues] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [submitError, setSubmitError] = useState(null);
  const [saving, setSaving] = useState(false);

  const set = (key) => (e) => {
    setValues((v) => ({
      ...v,
      [key]: e.target.value,
    }));
  };

  const validate = () => {
    const next = {};

    if (!values.shipment_ref.trim()) {
      next.shipment_ref = "Shipment reference is required";
    }

    ["declared_weight_kg", "declared_value"].forEach((key) => {
      if (
        values[key] !== "" &&
        (Number.isNaN(Number(values[key])) ||
          Number(values[key]) < 0)
      ) {
        next[key] = "Enter a non-negative number";
      }
    });

    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const submit = async (e) => {
    e.preventDefault();
    setSubmitError(null);

    if (!validate()) return;

    setSaving(true);

    try {
      const created = await createShipment({
        shipment_ref: values.shipment_ref.trim(),
        importer_name: toTextOrNull(values.importer_name),
        exporter_name: toTextOrNull(values.exporter_name),
        origin_country: toTextOrNull(values.origin_country),
        destination_country: toTextOrNull(values.destination_country),
        declared_category: toTextOrNull(values.declared_category),
        declared_contents: toTextOrNull(values.declared_contents),
        declared_weight_kg: toNumberOrNull(values.declared_weight_kg),
        declared_value: toNumberOrNull(values.declared_value),
      });

      onCreated(created);
    } catch (err) {
      setSubmitError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <form
      id={formId}
      onSubmit={submit}
      noValidate
      className="space-y-6"
    >
      {/* SHIPMENT IDENTIFICATION */}
      <section className="space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-700 pb-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-500/10 text-cyan-400">
            <Ship size={17} />
          </div>

          <div>
            <h3 className="text-sm font-semibold text-white">
              Shipment Identification
            </h3>
            <p className="text-xs text-slate-400">
              Enter the unique shipment reference
            </p>
          </div>
        </div>

        <Field
          label="Shipment reference"
          required
          htmlFor="sf-ref"
          error={errors.shipment_ref}
          hint="Unique ID, e.g. container or bill-of-lading number"
        >
          <input
            id="sf-ref"
            value={values.shipment_ref}
            onChange={set("shipment_ref")}
            placeholder="CONT-2026-0913"
            className={inputClass}
          />
        </Field>
      </section>

      {/* IMPORTER AND EXPORTER */}
      <section className="space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-700 pb-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-500/10 text-blue-400">
            <MapPin size={17} />
          </div>

          <div>
            <h3 className="text-sm font-semibold text-white">
              Trade and Route Details
            </h3>
            <p className="text-xs text-slate-400">
              Importer, exporter and shipping route
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Importer" htmlFor="sf-imp">
            <input
              id="sf-imp"
              value={values.importer_name}
              onChange={set("importer_name")}
              placeholder="Importer name"
              className={inputClass}
            />
          </Field>

          <Field label="Exporter" htmlFor="sf-exp">
            <input
              id="sf-exp"
              value={values.exporter_name}
              onChange={set("exporter_name")}
              placeholder="Exporter name"
              className={inputClass}
            />
          </Field>

          <Field label="Origin country" htmlFor="sf-org">
            <input
              id="sf-org"
              value={values.origin_country}
              onChange={set("origin_country")}
              placeholder="Origin country"
              className={inputClass}
            />
          </Field>

          <Field label="Destination country" htmlFor="sf-dst">
            <input
              id="sf-dst"
              value={values.destination_country}
              onChange={set("destination_country")}
              placeholder="Destination country"
              className={inputClass}
            />
          </Field>
        </div>
      </section>

      {/* CARGO DETAILS */}
      <section className="space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-700 pb-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-400">
            <Package size={17} />
          </div>

          <div>
            <h3 className="text-sm font-semibold text-white">
              Cargo Declaration
            </h3>
            <p className="text-xs text-slate-400">
              Declare the contents and shipment value
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Declared category" htmlFor="sf-cat">
            <input
              id="sf-cat"
              value={values.declared_category}
              onChange={set("declared_category")}
              placeholder="electronics"
              className={inputClass}
            />
          </Field>

          <div className="grid grid-cols-2 gap-3">
            <Field
              label="Weight (kg)"
              htmlFor="sf-wt"
              error={errors.declared_weight_kg}
            >
              <input
                id="sf-wt"
                type="number"
                min="0"
                step="0.01"
                value={values.declared_weight_kg}
                onChange={set("declared_weight_kg")}
                placeholder="0.00"
                className={inputClass}
              />
            </Field>

            <Field
              label="Value"
              htmlFor="sf-val"
              error={errors.declared_value}
            >
              <input
                id="sf-val"
                type="number"
                min="0"
                step="0.01"
                value={values.declared_value}
                onChange={set("declared_value")}
                placeholder="0.00"
                className={inputClass}
              />
            </Field>
          </div>
        </div>

        <Field
          label="Declared contents"
          htmlFor="sf-cont"
          hint="Free text from the invoice or manifest"
        >
          <textarea
            id="sf-cont"
            rows={3}
            value={values.declared_contents}
            onChange={set("declared_contents")}
            placeholder="Describe the declared cargo contents..."
            className={inputClass}
          />
        </Field>
      </section>

      {/* ERROR MESSAGE */}
      {submitError && (
        <InlineAlert>{submitError}</InlineAlert>
      )}

      {/* FORM ACTIONS */}
      <div className="flex flex-wrap justify-end gap-2 border-t border-slate-700 pt-4">
        {onCancel && (
          <Button
            type="button"
            variant="secondary"
            onClick={onCancel}
            disabled={saving}
          >
            Cancel
          </Button>
        )}

        <Button type="submit" loading={saving}>
          {saving ? "Saving..." : "Register Shipment"}
        </Button>
      </div>
    </form>
  );
}

export default ShipmentForm;
