import React, { useMemo, useState } from "react";
import { MODULES, RETAIL_MODULES, SALES_CRM_MODULES } from "./ECommerceModulePage";
import "./ECommerceDashboard.css";
import "./ECommerceModuleBook.css";

const money = value =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0
  }).format(Number(value || 0));

const MONEY_FIELDS = [
  "price", "amount", "total", "periodSpend"
];

export default function ECommerceModuleBook({ module, onNavigate, sector = "E-Commerce" }) {
  const isECommerce = sector === "E-Commerce";
  const config = (sector === "Sales & CRM" ? SALES_CRM_MODULES : isECommerce ? MODULES : RETAIL_MODULES)[module];
  const fields = (config?.fields || []).filter(field =>
    !isECommerce || !["periodSpend", "total", "amount", "price", "spent"].includes(field)
  );
  const safeConfig = config || {
    fields: [],
    labels: {},
    seed: [],
    description: ""
  };

  const [records, setRecords] = useState(() =>
    safeConfig.seed.map(row => ({ ...row }))
  );
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("All");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const dateField = fields.includes("date") ? "date" : fields.includes("dueDate") ? "dueDate" : fields.includes("closeDate") ? "closeDate" : null;

  const visible = useMemo(() => {
    const query = search.trim().toLowerCase();

    return records.filter(row => {
      const matchesSearch = fields.some(field =>
        String(row[field] ?? "").toLowerCase().includes(query)
      );

      const matchesStatus =
        status === "All" || row.status === status;

      const recordDate = dateField ? row[dateField] : "";

      const matchesFrom =
        !dateField || !fromDate || recordDate >= fromDate;

      const matchesTo =
        !dateField || !toDate || recordDate <= toDate;

      return matchesSearch && matchesStatus && matchesFrom && matchesTo;
    });
  }, [records, search, status, fromDate, toDate, config, dateField]);

  const totals = useMemo(() => {
    const amountField = fields.find(field =>
      ["total", "amount", "price", "periodSpend"].includes(field)
    );

    return {
      records: records.length,
      visible: visible.length,
      amount: amountField
        ? records.reduce((sum, row) => sum + Number(row[amountField] || 0), 0)
        : null,
      statuses: records.filter(row => row.status).length
    };
  }, [records, visible, config]);

  if (!config) {
    return <main className="ec-page"><h2>Book not found</h2></main>;
  }

  const exportCSV = () => {
    const rows = [
      fields.map(field => safeConfig.labels[field] || field),
      ...visible.map(row => fields.map(field => row[field] ?? ""))
    ];

    const csv = rows.map(row =>
      row.map(value => `"${String(value).replace(/"/g, '""')}"`).join(",")
    ).join("\r\n");

    const blob = new Blob(["\uFEFF" + csv], {
      type: "text/csv;charset=utf-8;"
    });

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `netryx-${sector.toLowerCase().replaceAll(" ", "-")}-${module.toLowerCase()}-book.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  const title = {
    Products: "Product Book",
    Customers: "Customer Book",
    Orders: "Order Book",
    Payments: "Payment Book",
    Returns: "Returns Book",
    Inventory: "Inventory Book",
    Sales: "Sales Book",
    Purchases: "Purchase Book"
  }[module];

  return (
    <main className="ec-page ec-module-book">
      <header className="ec-page-heading">
        <div>
          <div className="ec-breadcrumb">
            <button
              type="button"
              onClick={() => onNavigate?.(`sec:${sector}:Dashboard`)}
            >
              E-Commerce dashboard
            </button>
            <span>/</span>
            <button
              type="button"
              onClick={() => onNavigate?.(`sec:${sector}:${module}`)}
            >
              {module}
            </button>
            <span>/</span>
            <span>{title}</span>
          </div>
          <span className="ec-eyebrow">NETRYX {sector.toUpperCase()} / RECORDS</span>
          <h1>{title}</h1>
          <p>{safeConfig.description}</p>
        </div>

        <button
          type="button"
          className="ec-book-export"
          onClick={exportCSV}
        >
          Export CSV
        </button>
      </header>

      <div className="ec-book-preview">
        Sample preview data · Changes are local · Backend integration pending
      </div>

      <section className="ec-book-summary">
        <article>
          <span>Total records</span>
          <strong>{totals.records}</strong>
        </article>
        <article>
          <span>Matching records</span>
          <strong>{totals.visible}</strong>
        </article>
        {totals.amount !== null && (
          <article>
            <span>
              {module === "Products" ? "Catalogue value" :
                module === "Payments" ? "Recorded payments" :
                  module === "Returns" ? "Recorded refund value" :
                    module === "Orders" ? "Order value" : "Recorded value"}
            </span>
            <strong>{money(totals.amount)}</strong>
          </article>
        )}
        <article>
          <span>Records with status</span>
          <strong>{totals.statuses}</strong>
        </article>
      </section>

      <section className="ec-book-panel">
        <div className="ec-book-panel-heading">
          <div>
            <h2>{module} records</h2>
            <p>Browse the complete {module.toLowerCase()} register.</p>
          </div>
          <span>{visible.length} entries</span>
        </div>

        <div className="ec-book-filters">
          <input
            type="search"
            placeholder={`Search ${module.toLowerCase()} records`}
            value={search}
            onChange={event => setSearch(event.target.value)}
          />

          {fields.includes("status") && (
            <select
              value={status}
              onChange={event => setStatus(event.target.value)}
            >
              <option value="All">All statuses</option>
              {[...new Set(records.map(row => row.status).filter(Boolean))]
                .map(value => <option key={value}>{value}</option>)}
            </select>
          )}

          {dateField && (
            <>
              <label>
                From
                <input
                  type="date"
                  value={fromDate}
                  onChange={event => setFromDate(event.target.value)}
                />
              </label>
              <label>
                To
                <input
                  type="date"
                  value={toDate}
                  onChange={event => setToDate(event.target.value)}
                />
              </label>
            </>
          )}

          <button
            type="button"
            onClick={() => {
              setSearch("");
              setStatus("All");
              setFromDate("");
              setToDate("");
            }}
          >
            Clear filters
          </button>
        </div>

        <div className="ec-book-table-wrap">
          <table className="ec-book-table">
            <thead>
              <tr>
                <th>#</th>
                {fields.map(field => (
                  <th key={field}>{safeConfig.labels[field] || field}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visible.map((row, index) => (
                <tr key={row.id ?? index}>
                  <td>{String(index + 1).padStart(2, "0")}</td>
                  {fields.map(field => (
                    <td key={field}>
                      {field === "status" ? (
                        <span className={`ec-book-status ${String(row[field]).toLowerCase().replaceAll(" ", "-")}`}>
                          {row[field] || "—"}
                        </span>
                      ) : MONEY_FIELDS.includes(field) ? (
                        money(row[field])
                      ) : (
                        row[field] ?? "—"
                      )}
                    </td>
                  ))}
                </tr>
              ))}
              {!visible.length && (
                <tr>
                  <td
                    colSpan={fields.length + 1}
                    className="ec-book-empty"
                  >
                    No records match the selected filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
