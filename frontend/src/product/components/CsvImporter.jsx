import { useState } from "react";
import { API } from "@/lib/apiBase";
import { api } from "../api";
import { BusyButton, ErrorNote } from "./ui";

const FIELDS = [
  { key: "bill_datetime", label: "Date and time", required: true },
  { key: "bill_total", label: "Bill total", required: true },
  { key: "bill_id", label: "Bill number", required: false },
  { key: "covers", label: "Covers", required: false },
  { key: "items", label: "Items", required: false },
  { key: "phone", label: "Customer phone", required: false },
  { key: "currency", label: "Currency", required: false },
];

export function CsvImporter({ token, onImported }) {
  const [preview, setPreview] = useState(null);
  const [mapping, setMapping] = useState({});
  const [consent, setConsent] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onFile(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const data = new FormData();
      data.append("file", file);
      const body = await api("/outlet/bills/preview", { method: "POST", token, formData: data });
      const next = { ...body.suggested_mapping };
      Object.entries(body.saved_mapping || {}).forEach(([field, header]) => {
        if (body.headers.includes(header)) next[field] = header;
      });
      setMapping(next);
      setPreview(body);
    } catch (err) {
      setPreview(null);
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function commit() {
    setBusy(true);
    setError("");
    try {
      const body = await api("/outlet/bills/import", {
        method: "POST",
        token,
        body: {
          token: preview.token,
          mapping,
          consent_basis: consent ? "owner_confirmed_pos_consent" : null,
        },
      });
      setResult(body);
      setPreview(null);
      onImported?.(body);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const missingRequired = FIELDS.some((field) => field.required && !mapping[field.key]);

  return (
    <div className="stack" data-testid="csv-importer">
      <p className="quiet">
        Export a sales or bills report as CSV. The first row should be the column names. Mapping is saved for this outlet, and uploading the same bills again does not double-count.
      </p>
      <p className="hint">
        <a href={`${API}/fixtures/sample-pos.csv`}>Download a sample CSV</a>
      </p>
      <label className="field">
        <span>CSV file</span>
        <input type="file" accept=".csv,text/csv" onChange={onFile} data-testid="csv-file" />
      </label>
      <ErrorNote>{error}</ErrorNote>
      {preview ? (
        <div className="stack">
          <p className="quiet">
            {preview.filename}: {preview.row_count} rows. Check the mapping, then import.
          </p>
          {FIELDS.map((field) => (
            <label className="map-row" key={field.key}>
              <span>
                {field.label}
                {field.required ? " *" : ""}
              </span>
              <select
                value={mapping[field.key] || ""}
                onChange={(event) => setMapping((current) => ({ ...current, [field.key]: event.target.value }))}
                data-testid={`csv-map-${field.key}`}
              >
                <option value="">{field.required ? "Choose a column" : "Not in this file"}</option>
                {preview.headers.map((header) => (
                  <option key={header} value={header}>
                    {header}
                  </option>
                ))}
              </select>
            </label>
          ))}
          <div className="table-wrap">
            <table className="sample-table">
              <thead>
                <tr>
                  {preview.headers.map((header) => (
                    <th key={header}>{header}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.sample_rows.map((row, index) => (
                  <tr key={index}>
                    {preview.headers.map((header) => (
                      <td key={header}>{row[header]}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <label className="checkline">
            <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} data-testid="csv-consent" />
            <span>
              This file includes customer phone numbers that already have a consent basis I can show. If this is off, phones are stored only as a hash. They are not usable for WhatsApp.
            </span>
          </label>
          <BusyButton busy={busy} type="button" onClick={commit} disabled={missingRequired} data-testid="csv-import">
            Import bills
          </BusyButton>
        </div>
      ) : null}
      {result ? (
        <div className="panel" data-testid="csv-result">
          <p className="ok-note">
            Added {result.inserted}. Skipped {result.skipped_duplicates} duplicate{result.skipped_duplicates === 1 ? "" : "s"}.
            {result.file_seen_before ? " This file was uploaded before." : ""}
          </p>
          {result.failed_rows?.length ? (
            <ul className="gap-list">
              {result.failed_rows.map((row) => (
                <li key={row.row}>
                  Row {row.row}: {row.error}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
