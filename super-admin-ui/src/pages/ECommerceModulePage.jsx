import RetailPayments from "./RetailPayments";
import ECommercePayments from "./ECommercePayments";
import React, { useMemo, useState } from "react";
import "./ECommerceModules.css";

export const MODULES = {
  Products: {
    description: "Manage your product catalogue, pricing and availability.",
    fields: ["name", "sku", "category", "price", "stock", "status"],
    labels: { name: "Product", sku: "SKU", category: "Category", price: "Price (₹)", stock: "Stock", status: "Status" },
    seed: [
      { id: 1, name: "Classic Cotton Shirt", sku: "PRD-001", category: "Apparel", price: 1200, stock: 34, status: "Active" },
      { id: 2, name: "Everyday Sneakers", sku: "PRD-002", category: "Footwear", price: 2400, stock: 5, status: "Low stock" },
      { id: 3, name: "Premium Backpack", sku: "PRD-003", category: "Accessories", price: 1800, stock: 21, status: "Active" },
      { id: 4, name: "Essential Watch", sku: "PRD-004", category: "Accessories", price: 3200, stock: 0, status: "Out of stock" }
    ]
  },
  Customers: {
    description: "View customer profiles, contact details and purchase activity.",
    fields: ["name", "email", "phone", "orders", "periodSpend", "status"],
    labels: { name: "Customer", email: "Email", phone: "Phone", orders: "Orders", periodSpend: "Period spend (₹)", status: "Status" },
    seed: [
      { id: 1, name: "Aarav Sharma", email: "aarav@example.com", phone: "+91 98765 43210", orders: 8, status: "Active" },
      { id: 2, name: "Meera Kapoor", email: "meera@example.com", phone: "+91 98765 43211", orders: 5, status: "Active" },
      { id: 3, name: "Rohan Verma", email: "rohan@example.com", phone: "+91 98765 43212", orders: 1, status: "New" }
    ]
  },
  Orders: {
    description: "Review customer orders and update their processing status.",
    fields: ["order", "customer", "date", "total", "payment", "status"],
    labels: { order: "Order ID", customer: "Customer", date: "Date", total: "Order total (₹)", payment: "Payment", status: "Order status" },
    seed: [
      { id: 1, order: "ORD-1001", customer: "Aarav Sharma", date: "2026-12-21", total: 3600, payment: "Paid", status: "Processing" },
      { id: 2, order: "ORD-1002", customer: "Meera Kapoor", date: "2026-12-21", total: 2400, payment: "Paid", status: "Pending" },
      { id: 3, order: "ORD-1003", customer: "Rohan Verma", date: "2026-12-20", total: 1200, payment: "Pending", status: "Pending" }
    ]
  },
  Payments: {
    description: "Track payment transactions, methods and payment outcomes.",
    fields: ["transaction", "order", "customer", "method", "amount", "date", "status"],
    labels: { transaction: "Transaction ID", order: "Order", customer: "Customer", method: "Method", amount: "Amount (₹)", date: "Date", status: "Payment status" },
    seed: [
      { id: 1, transaction: "PAY-5001", order: "ORD-1001", customer: "Aarav Sharma", method: "UPI", amount: 3600, date: "2026-12-21", status: "Successful" },
      { id: 2, transaction: "PAY-5002", order: "ORD-1002", customer: "Meera Kapoor", method: "Card", amount: 2400, date: "2026-12-21", status: "Successful" },
      { id: 3, transaction: "PAY-5003", order: "ORD-1003", customer: "Rohan Verma", method: "UPI", amount: 1200, date: "2026-12-20", status: "Pending" }
    ]
  },
  Returns: {
    description: "Review return requests and record their current resolution status.",
    fields: ["return", "order", "customer", "reason", "amount", "date", "status"],
    labels: { return: "Return ID", order: "Order", customer: "Customer", reason: "Reason", amount: "Refund amount (₹)", date: "Requested", status: "Return status" },
    seed: [
      { id: 1, return: "RET-2001", order: "ORD-0991", customer: "Meera Kapoor", reason: "Size issue", amount: 1200, date: "2026-12-20", status: "Requested" },
      { id: 2, return: "RET-2002", order: "ORD-0984", customer: "Aarav Sharma", reason: "Damaged item", amount: 2400, date: "2026-12-19", status: "Approved" }
    ]
  },
  Inventory: {
    description: "Monitor available stock, reserved units and replenishment needs.",
    fields: ["sku", "product", "warehouse", "available", "reserved", "reorder", "status"],
    labels: { sku: "SKU", product: "Product", warehouse: "Warehouse", available: "Available", reserved: "Reserved", reorder: "Reorder level", status: "Stock status" },
    seed: [
      { id: 1, sku: "PRD-001", product: "Classic Cotton Shirt", warehouse: "Main Warehouse", available: 34, reserved: 4, reorder: 10, status: "Healthy" },
      { id: 2, sku: "PRD-002", product: "Everyday Sneakers", warehouse: "Main Warehouse", available: 5, reserved: 2, reorder: 10, status: "Low stock" },
      { id: 3, sku: "PRD-004", product: "Essential Watch", warehouse: "Main Warehouse", available: 0, reserved: 0, reorder: 5, status: "Out of stock" }
    ]
  }
};

export const RETAIL_MODULES = {
  ...MODULES,
  Products: {
    ...MODULES.Products,
    description: "Manage retail products, pricing and store availability."
  },
  Customers: {
    ...MODULES.Customers,
    description: "Manage customer profiles and retail purchase activity."
  },
  Returns: {
    ...MODULES.Returns,
    description: "Review retail return requests and resolutions."
  },
  Inventory: {
    ...MODULES.Inventory,
    description: "Monitor retail stock, available units and replenishment."
  },
  Sales: {
    description: "Record retail sales and track payment and transaction status.",
    fields: ["sale", "customer", "date", "items", "total", "payment", "status"],
    labels: {
      sale: "Sale ID", customer: "Customer", date: "Sale date",
      items: "Items", total: "Sale total (₹)", payment: "Payment method",
      status: "Sale status"
    },
    seed: [
      { id: 1, sale: "SAL-1001", customer: "Aarav Sharma", date: "2026-12-22", items: 2, total: 3600, payment: "UPI", status: "Completed" },
      { id: 2, sale: "SAL-1002", customer: "Meera Kapoor", date: "2026-12-22", items: 1, total: 2400, payment: "Card", status: "Completed" },
      { id: 3, sale: "SAL-1003", customer: "Rohan Verma", date: "2026-12-21", items: 1, total: 1200, payment: "Cash", status: "Pending" }
    ]
  },
  Purchases: {
    description: "Manage supplier purchases and incoming stock orders.",
    fields: ["purchase", "supplier", "date", "items", "total", "payment", "status"],
    labels: {
      purchase: "Purchase ID", supplier: "Supplier", date: "Purchase date",
      items: "Items", total: "Purchase total (₹)", payment: "Payment status",
      status: "Purchase status"
    },
    seed: [
      { id: 1, purchase: "PUR-1001", supplier: "Northstar Apparel", date: "2026-12-20", items: 40, total: 18000, payment: "Paid", status: "Received" },
      { id: 2, purchase: "PUR-1002", supplier: "Urban Footwear Co.", date: "2026-12-21", items: 25, total: 32000, payment: "Pending", status: "Ordered" },
      { id: 3, purchase: "PUR-1003", supplier: "Prime Accessories", date: "2026-12-22", items: 15, total: 12500, payment: "Pending", status: "Pending" }
    ]
  }
};


export const SALES_CRM_MODULES = {
  Leads: {
    description: "Capture prospects, qualify interest and manage lead ownership.",
    fields: ["lead", "company", "email", "phone", "source", "owner", "score", "status"],
    labels: {
      lead: "Lead name", company: "Company", email: "Email", phone: "Phone",
      source: "Lead source", owner: "Lead owner", score: "Lead score", status: "Lead status"
    },
    seed: [
      { id: 1, lead: "Aarav Sharma", company: "Northstar Retail", email: "aarav@northstar.example", phone: "+91 98765 43210", source: "Website", owner: "Priya", score: 92, status: "Qualified" },
      { id: 2, lead: "Meera Kapoor", company: "Kapoor Living", email: "meera@kapoorliving.example", phone: "+91 98765 43211", source: "Referral", owner: "Rohan", score: 78, status: "Contacted" },
      { id: 3, lead: "Rohan Verma", company: "Verma Technologies", email: "rohan@vermatech.example", phone: "+91 98765 43212", source: "Social media", owner: "Priya", score: 61, status: "New" },
      { id: 4, lead: "Ananya Singh", company: "Brightpath Studio", email: "ananya@brightpath.example", phone: "+91 98765 43213", source: "Campaign", owner: "Karan", score: 85, status: "Qualified" }
    ]
  },
  Opportunities: {
    description: "Track potential deals, sales stages, values and expected close dates.",
    fields: ["opportunity", "customer", "owner", "stage", "amount", "probability", "closeDate", "status"],
    labels: {
      opportunity: "Opportunity", customer: "Customer", owner: "Owner", stage: "Sales stage",
      amount: "Deal value (₹)", probability: "Probability (%)", closeDate: "Expected close",
      status: "Status"
    },
    seed: [
      { id: 1, opportunity: "Northstar annual contract", customer: "Northstar Retail", owner: "Priya", stage: "Proposal", amount: 185000, probability: 75, closeDate: "2026-12-29", status: "Open" },
      { id: 2, opportunity: "Kapoor store expansion", customer: "Kapoor Living", owner: "Rohan", stage: "Negotiation", amount: 95000, probability: 60, closeDate: "2027-01-08", status: "Negotiation" },
      { id: 3, opportunity: "Verma CRM rollout", customer: "Verma Technologies", owner: "Karan", stage: "Qualified", amount: 65000, probability: 40, closeDate: "2027-01-15", status: "Open" },
      { id: 4, opportunity: "Brightpath renewal", customer: "Brightpath Studio", owner: "Priya", stage: "Closed won", amount: 42000, probability: 100, closeDate: "2026-12-18", status: "Won" }
    ]
  },
  Customers: {
    description: "Manage customer profiles, contact information and relationship value.",
    fields: ["name", "company", "email", "phone", "owner", "lifetimeValue", "status"],
    labels: {
      name: "Customer", company: "Company", email: "Email", phone: "Phone",
      owner: "Account owner", lifetimeValue: "Lifetime value (₹)", status: "Relationship status"
    },
    seed: [
      { id: 1, name: "Aarav Sharma", company: "Northstar Retail", email: "aarav@northstar.example", phone: "+91 98765 43210", owner: "Priya", lifetimeValue: 245000, status: "Active" },
      { id: 2, name: "Meera Kapoor", company: "Kapoor Living", email: "meera@kapoorliving.example", phone: "+91 98765 43211", owner: "Rohan", lifetimeValue: 128000, status: "Active" },
      { id: 3, name: "Rohan Verma", company: "Verma Technologies", email: "rohan@vermatech.example", phone: "+91 98765 43212", owner: "Karan", lifetimeValue: 42000, status: "New" }
    ]
  },
  Sales: {
    description: "Review sales orders, customer transactions and payment status.",
    fields: ["sale", "customer", "date", "owner", "items", "amount", "payment", "status"],
    labels: {
      sale: "Sales reference", customer: "Customer", date: "Sale date", owner: "Sales owner",
      items: "Items", amount: "Sales amount (₹)", payment: "Payment status", status: "Sales status"
    },
    seed: [
      { id: 1, sale: "SAL-3001", customer: "Northstar Retail", date: "2026-12-22", owner: "Priya", items: 4, amount: 68500, payment: "Paid", status: "Completed" },
      { id: 2, sale: "SAL-3002", customer: "Kapoor Living", date: "2026-12-22", owner: "Rohan", items: 2, amount: 42000, payment: "Pending", status: "Pending" },
      { id: 3, sale: "SAL-3003", customer: "Verma Technologies", date: "2026-12-21", owner: "Karan", items: 3, amount: 31500, payment: "Paid", status: "Completed" }
    ]
  },
  "Activities & Follow-ups": {
    description: "Schedule calls, meetings and follow-ups, and track what needs attention.",
    fields: ["activity", "relatedTo", "type", "owner", "dueDate", "priority", "status"],
    labels: {
      activity: "Activity", relatedTo: "Related contact / company", type: "Activity type",
      owner: "Assigned to", dueDate: "Due date", priority: "Priority", status: "Status"
    },
    seed: [
      { id: 1, activity: "Call about annual contract", relatedTo: "Aarav Sharma", type: "Call", owner: "Priya", dueDate: "2026-12-23", priority: "High", status: "Pending" },
      { id: 2, activity: "Send revised proposal", relatedTo: "Kapoor Living", type: "Email", owner: "Rohan", dueDate: "2026-12-24", priority: "Medium", status: "In progress" },
      { id: 3, activity: "Product demonstration", relatedTo: "Verma Technologies", type: "Meeting", owner: "Karan", dueDate: "2026-12-20", priority: "High", status: "Overdue" },
      { id: 4, activity: "Confirm renewal details", relatedTo: "Brightpath Studio", type: "Follow-up", owner: "Priya", dueDate: "2026-12-22", priority: "Low", status: "Completed" }
    ]
  }
};

const STATUS_NEXT = {
  Products: ["Active", "Inactive"],
  Customers: ["Active", "Inactive"],
  Orders: ["Pending", "Processing", "Shipped", "Delivered", "Cancelled"],
  Payments: ["Pending", "Successful", "Failed", "Refunded"],
  Returns: ["Requested", "Approved", "Rejected", "Received", "Refunded"],
  Inventory: ["Healthy", "Low stock", "Out of stock"],
  Sales: ["Pending", "Completed", "Cancelled"],
  Purchases: ["Pending", "Ordered", "Received", "Cancelled"],
  Leads: ["New", "Contacted", "Qualified", "Converted", "Lost"],
  Opportunities: ["Open", "Negotiation", "Won", "Lost"],
  Customers: ["Active", "Inactive"],
  Sales: ["Pending", "Completed", "Cancelled"],
  "Activities & Follow-ups": ["Pending", "In progress", "Completed", "Overdue"]
};

const money = value => `₹${Number(value || 0).toLocaleString("en-IN")}`;


function ProductsWorkspace({ onNavigate, sector = "E-Commerce" }) {
  const productConfig = (sector === "Retail" ? RETAIL_MODULES : MODULES).Products;
  const isECommerce = sector === "E-Commerce";
  const [records, setRecords] = useState(() => [...productConfig.seed]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("All");
  const [stockFilter, setStockFilter] = useState("All");
  const [selected, setSelected] = useState([]);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({});
  const [notice, setNotice] = useState("");

  const [productKpi, setProductKpi] = useState("");

  const categories = [...new Set(records.map(p => p.category).filter(Boolean))];

  const visible = useMemo(() => records.filter(p => {
    const q = search.toLowerCase();
    const matchesSearch = [p.name, p.sku, p.category, p.brand]
      .some(v => String(v || "").toLowerCase().includes(q));
    const matchesCategory = category === "All" || p.category === category;
    const matchesStock = stockFilter === "All" ||
      (stockFilter === "In stock" && Number(p.stock) > 0) ||
      (stockFilter === "Low stock" && Number(p.stock) > 0 && Number(p.stock) <= 10) ||
      (stockFilter === "Out of stock" && Number(p.stock) === 0);
    const matchesKpi =
      !productKpi ||
      (productKpi === "Total products") ||
      (productKpi === "In stock" && Number(p.stock) > 10) ||
      (productKpi === "Low stock" && Number(p.stock) > 0 && Number(p.stock) <= 10) ||
      (productKpi === "Out of stock" && Number(p.stock) === 0) ||
      (productKpi === "Active listings" && p.status === "Active") ||
      (productKpi === "Total units in stock" && Number(p.stock) > 0);

    return matchesSearch && matchesCategory && matchesStock && matchesKpi;
  }), [records, search, category, stockFilter, productKpi]);

  const totalStock = records.reduce((sum, p) => sum + Number(p.stock || 0), 0);
  const lowStock = records.filter(p => Number(p.stock) > 0 && Number(p.stock) <= 10).length;
  const outOfStock = records.filter(p => Number(p.stock) === 0).length;
  const inventoryValue = records.reduce((sum, p) => sum + Number(p.price || 0) * Number(p.stock || 0), 0);

  const money = value => `₹${Number(value || 0).toLocaleString("en-IN")}`;
  const stockLabel = p => Number(p.stock) === 0 ? "Out of stock" :
    Number(p.stock) <= 10 ? "Low stock" : "In stock";

  const openForm = product => {
    const productForm = product ? { ...product } : {
      name: "", sku: "", category: "", brand: "", price: "",
      stock: "", status: "Active"
    };
    if (isECommerce) delete productForm.price;
    setForm(productForm);
    setEditing(product ? product.id : "new");
  };

  const save = event => {
    event.preventDefault();
    const item = {
      ...form,
      ...(isECommerce ? {} : { price: Number(form.price || 0) }),
      stock: Number(form.stock || 0)
    };
    if (isECommerce) delete item.price;
    if (editing === "new") {
      item.id = Date.now();
      setRecords(current => [item, ...current]);
      setNotice("Product added to this preview.");
    } else {
      setRecords(current => current.map(p => p.id === editing ? item : p));
      setNotice("Product updated in this preview.");
    }
    setEditing(null);
  };

  const removeSelected = () => {
    if (!selected.length || !window.confirm(`Delete ${selected.length} selected product(s) from this preview?`)) return;
    setRecords(current => current.filter(p => !selected.includes(p.id)));
    setSelected([]);
    setNotice("Selected products deleted from this preview.");
  };

  const exportCsv = () => {
    const fields = ["name", "sku", "category", "brand",
      ...(!isECommerce ? ["price"] : []), "stock", "status"];
    const rows = [fields, ...visible.map(p => fields.map(f => p[f] ?? ""))];
    const csv = rows.map(row => row.map(v => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "netryx-products.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const toggleAll = checked => setSelected(checked ? visible.map(p => p.id) : []);
  const toggleOne = (id, checked) => setSelected(current =>
    checked ? [...current, id] : current.filter(x => x !== id)
  );

  return (
    <main className="ecm-page ecp-page">
      <div className="ecm-topline">
        <button className="ecm-back" onClick={() => onNavigate?.(`sec:${sector}:Dashboard`)}>← {sector} overview</button>
        <span className="ecm-preview">Preview data · Changes are local</span>
      </div>

      <header className="ecm-heading">
        <div>
          <div className="ecm-kicker">NETRYX {sector.toUpperCase()} / CATALOGUE</div>
          <h1>Products</h1>
          <p>{isECommerce
            ? "Manage your product catalogue and stock availability."
            : "Manage your catalogue, pricing, stock availability and product details."}</p>
        </div>
        <div className="ecm-actions">
          <button className="ecm-btn ecm-btn-secondary" onClick={() => onNavigate?.(`sec:${sector}:ProductsBook`)}>Open product book</button>
          <button className="ecm-btn ecm-btn-secondary" onClick={exportCsv}>↓ Export CSV</button>
          <button className="ecm-btn ecm-btn-primary" onClick={() => openForm(null)}>＋ Add product</button>
        </div>
      </header>

      {notice && <div className="ecm-notice">{notice}<button onClick={() => setNotice("")}>Dismiss</button></div>}

      <section className="ecp-stats">
        {[
          ["Total products", records.length, "Products in your catalogue", "orange", "▦"],
          ["In stock", records.filter(p => Number(p.stock) > 10).length, "Products above low-stock level", "green", "✓"],
          ["Low stock", lowStock, "Products need replenishment", "amber", "!"],
          ["Out of stock", outOfStock, "Products unavailable", "red", "↗"]
        ].map(([label, value, hint, color, icon]) => (
          <article
            key={label}
            className={`ecp-stat ecp-stat-${color} ecm-clickable-kpi ${productKpi === label ? "ecm-kpi-active" : ""}`}
            role="button"
            tabIndex={0}
            aria-pressed={productKpi === label}
            onClick={() => {
              setProductKpi(current => current === label ? "" : label);
              setSearch("");
              setCategory("All");
              setStockFilter("All");
            }}
            onKeyDown={e => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                e.currentTarget.click();
              }
            }}
          >
            <div className="ecp-stat-top"><span>{label}</span><i>{icon}</i></div>
            <strong>{value}</strong><small>{hint}</small>
          </article>
        ))}
      </section>

      <section className="ecp-value-strip">
        {!isECommerce && <div><span>Inventory retail value</span><strong>{money(inventoryValue)}</strong></div>}
        <div><span>Total units in stock</span><strong>{totalStock.toLocaleString("en-IN")}</strong></div>
        <div><span>Active listings</span><strong>{records.filter(p => p.status === "Active").length}</strong></div>
      </section>

      <section className="ecm-panel ecp-catalogue">
        <div className="ecp-panel-heading">
          <div><h2>Product catalogue</h2><p>Browse and manage every item in your store.</p></div>
          <span>{visible.length} of {records.length} products</span>
        </div>
        <div className="ecm-toolbar ecp-toolbar">
          <input aria-label="Search products" value={search} onChange={e => setSearch(e.target.value)} placeholder="⌕  Search by product, SKU or brand..." />
          {productKpi && <button type="button" className="ecm-btn ecm-btn-secondary"
            onClick={() => setProductKpi("")}>Clear: {productKpi} ×</button>}
          <select aria-label="Filter by category" value={category} onChange={e => setCategory(e.target.value)}>
            <option value="All">All categories</option>
            {categories.map(c => <option key={c}>{c}</option>)}
          </select>
          <select aria-label="Filter by stock" value={stockFilter} onChange={e => setStockFilter(e.target.value)}>
            <option value="All">All stock levels</option>
            <option>In stock</option><option>Low stock</option><option>Out of stock</option>
          </select>
        </div>


        <div className="ecm-table-scroll">
          <table className="ecm-table ecp-table">
            <thead><tr>
              <th>Product</th><th>SKU</th><th>Category</th>
              {!isECommerce && <th>Price</th>}
              <th>Stock</th><th>Status</th><th>Actions</th>
            </tr></thead>
            <tbody>
              {visible.map((p, index) => <tr key={p.id}>
                <td><div className="ecp-product-cell">
                  <div className={`ecp-thumb ecp-thumb-${index % 4}`}><span>{(p.name || "P").slice(0, 1).toUpperCase()}</span></div>
                  <div><strong>{p.name}</strong><small>{p.brand || "No brand added"}</small></div>
                </div></td>
                <td><span className="ecp-sku">{p.sku || "—"}</span></td>
                <td>{p.category || "—"}</td>
                {!isECommerce && <td><strong>{money(p.price)}</strong></td>}
                <td><span className={`ecp-stock ${stockLabel(p).toLowerCase().replaceAll(" ", "-")}`}>{p.stock} units</span></td>
                <td><span className={`ecm-status ${String(p.status).toLowerCase().replaceAll(" ", "-")}`}>{p.status}</span></td>
                <td><div className="ecm-row-actions">
                  <button onClick={() => openForm(p)}>Edit</button>
                </div></td>
              </tr>)}
              {!visible.length && <tr><td colSpan={isECommerce ? 6 : 7} className="ecm-empty">No products match these filters. Try another search or add a product.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      {editing !== null && <div className="ecm-modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) setEditing(null); }}>
        <form className="ecm-modal ecp-modal" onSubmit={save}>
          <div className="ecm-modal-heading">
            <div><span className="ecm-kicker">PRODUCT CATALOGUE</span><h2>{editing === "new" ? "Add new product" : "Edit product"}</h2></div>
            <button type="button" onClick={() => setEditing(null)} aria-label="Close">×</button>
          </div>
          <p className="ecp-form-intro">Add the product information and inventory details below.</p>
          <div className="ecm-form-grid">
            {[
              ["name", "Product name", "text"], ["sku", "SKU / Product code", "text"],
              ["category", "Category", "text"], ["brand", "Brand", "text"],
              ...(!isECommerce ? [["price", "Selling price (₹)", "number"]] : []),
              ["stock", "Available stock", "number"]
            ].map(([key, label, type]) => <label key={key}>
              <span>{label}</span>
              <input required={["name", "sku"].includes(key) || (!isECommerce && key === "price")} min={type === "number" ? "0" : undefined}
                type={type} value={form[key] ?? ""} onChange={e => setForm(current => ({ ...current, [key]: e.target.value }))}
                placeholder={`Enter ${label.toLowerCase()}`} />
            </label>)}
            <label><span>Listing status</span>
              <select value={form.status || "Active"} onChange={e => setForm(current => ({ ...current, status: e.target.value }))}>
                <option>Active</option><option>Inactive</option>
              </select>
            </label>
          </div>
          <div className="ecm-modal-actions">
            {editing !== "new" && (
              <button
                type="button"
                className="ecm-btn ecm-delete"
                onClick={() => {
                  if (!window.confirm("Delete this product from the preview?")) return;
                  setRecords(current => current.filter(product => product.id !== editing));
                  setEditing(null);
                  setNotice("Product deleted from this preview.");
                }}
              >
                Delete product
              </button>
            )}
            <button type="button" className="ecm-btn ecm-btn-secondary" onClick={() => setEditing(null)}>Cancel</button>
            <button type="submit" className="ecm-btn ecm-btn-primary">{editing === "new" ? "Add product" : "Save changes"}</button>
          </div>
        </form>
      </div>}
    </main>
  );
}

export default function ECommerceModulePage({ module, onNavigate, sector = "E-Commerce" }) {
  const isSalesCRM = sector === "Sales & CRM";
  const config = (isSalesCRM ? SALES_CRM_MODULES : sector === "Retail" ? RETAIL_MODULES : MODULES)[module];
  const isECommerce = sector === "E-Commerce";
  const moduleFields = (config?.fields || []).filter(field =>
    !isECommerce || !["periodSpend", "total", "amount", "price", "spent"].includes(field)
  );
  const [records, setRecords] = useState(() => config ? config.seed : []);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("All");
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({});
  const [notice, setNotice] = useState("");
  const [customerPeriod, setCustomerPeriod] = useState("Weekly");
  const [activeKpi, setActiveKpi] = useState("");

  const kpiMatches = (row, label) => {
    const statuses = {
      "Active customers": ["Active"],
      "New customers": ["New"],
      "Processing": ["Processing"],
      "Pending": ["Pending"],
      "Shipped": ["Shipped"],
      "Successful": ["Successful"],
      "Failed": ["Failed"],
      "Requested": ["Requested"],
      "Approved": ["Approved"],
      "Received": ["Received"],
      "Completed": ["Completed"],
      "Needs attention": ["Low stock", "Out of stock"],
      "New leads": ["New"],
      "Qualified leads": ["Qualified"],
      "Won opportunities": ["Won"],
      "Lost opportunities": ["Lost"],
      "Active customers": ["Active"],
      "Completed sales": ["Completed"],
      "Pending sales": ["Pending"],
      "Completed activities": ["Completed"],
      "Overdue": ["Overdue"]
    };

    if (statuses[label]) return statuses[label].includes(row.status);
    if (label === "Open opportunities") return !["Won", "Lost"].includes(row.status);
    if (label === "High-score leads") return Number(row.score || 0) >= 80;
    if (label === "Customer value") return Number(row.lifetimeValue || 0) > 0;
    if (label === "Pipeline value") return Number(row.amount || 0) > 0;
    if (label === "Sales value") return Number(row.amount || 0) > 0;
    if (label === "Due today") return row.dueDate === new Date().toISOString().slice(0, 10);
    if (label === "Collected") return row.status === "Successful";
    if (label === "Available units") return Number(row.available || 0) > 0;
    if (label === "Reserved units") return Number(row.reserved || 0) > 0;
    if (label === "Orders placed" || label === "Total orders" && module === "Customers")
      return Number(row.orders || 0) > 0;
    if (label === "Sales value" || label === "Purchase value" || label === "Order value")
      return Number(row.total || 0) > 0;
    if (label === "Refund value") return Number(row.amount || 0) > 0;
    return true;
  };


  const visible = useMemo(() => records.filter(row => {
    const matchesSearch = moduleFields.some(field =>
      String(row[field] ?? "").toLowerCase().includes(search.toLowerCase())
    );
    const matchesFilter = filter === "All" || row.status === filter;
    return matchesSearch && matchesFilter && kpiMatches(row, activeKpi);
  }), [records, search, filter, moduleFields, activeKpi]);


  const [showRetailPayments, setShowRetailPayments] = useState(false);

  if (sector === "Retail" && module === "Sales" && showRetailPayments) {
    const paymentSeed = RETAIL_MODULES.Sales.seed.map((sale, i) => ({
      id: sale.id,
      transaction: `PAY-${5001 + i}`,
      order: sale.sale,
      customer: sale.customer,
      method: sale.payment,
      amount: sale.total,
      date: sale.date,
      status: sale.status === "Completed" ? "Successful" : "Pending"
    }));

    return <RetailPayments
      seed={paymentSeed}
      onNavigate={() => setShowRetailPayments(false)}
    />;
  }

  if (!config) return <main className="ecm-page"><h2>Module not found</h2></main>;
  if (isECommerce && module === "Payments")
    return <ECommercePayments seed={config.seed} onNavigate={onNavigate} />;

  if (module === "Products") return <ProductsWorkspace onNavigate={onNavigate} sector={sector} />;

  const startAdd = () => {
    setForm(Object.fromEntries(moduleFields.map(field => [field, ""])));
    setEditing("new");
  };

  const startEdit = row => {
    setForm({ ...row });
    setEditing(row.id);
  };

  const save = event => {
    event.preventDefault();
    const updated = { ...form };
    if (editing === "new") {
      updated.id = Date.now();
      setRecords(current => [updated, ...current]);
      setNotice("Record added to this preview.");
    } else {
      setRecords(current => current.map(row => row.id === editing ? updated : row));
      setNotice("Record updated in this preview.");
    }
    setEditing(null);
  };

  const remove = row => {
    if (!window.confirm("Delete this record from the preview?")) return;
    setRecords(current => current.filter(item => item.id !== row.id));
  };

  const advanceStatus = row => {
    const choices = STATUS_NEXT[module] || [];
    const currentIndex = choices.indexOf(row.status);
    const next = choices[(currentIndex + 1) % choices.length];
    setRecords(current => current.map(item => item.id === row.id ? { ...item, status: next } : item));
  };

  const exportCsv = () => {
    const rows = [moduleFields.map(field => config.labels[field] || field),
      ...visible.map(row => moduleFields.map(field => row[field] ?? ""))];
    const csv = rows.map(row => row.map(value =>
      `"${String(value).replace(/"/g, '""')}"`
    ).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `netryx-${sector.toLowerCase().replaceAll(" ", "-")}-${module.toLowerCase()}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const statusOptions = [...new Set(records.map(row => row.status).filter(Boolean))];

  const sum = field => records.reduce((total, row) => total + Number(row[field] || 0), 0);
  const countStatus = (...statuses) =>
    records.filter(row => statuses.includes(row.status)).length;


  const customerTransactions = module === "Customers"
    ? (sector === "Retail" ? RETAIL_MODULES.Sales.seed : MODULES.Orders.seed)
    : [];

  const customerSpend = customerName => {
    const days = customerPeriod === "Weekly" ? 7 : 30;
    const latestDate = customerTransactions.reduce(
      (latest, row) => row.date && row.date > latest ? row.date : latest, ""
    );
    if (!latestDate) return 0;
    const end = new Date(`${latestDate}T23:59:59`);
    const start = new Date(end);
    start.setDate(start.getDate() - days + 1);

    return customerTransactions.reduce((total, row) => {
      if (row.customer !== customerName || !row.date) return total;
      const date = new Date(`${row.date}T12:00:00`);
      const paid = sector === "Retail"
        ? row.status === "Completed"
        : row.payment === "Paid";
      return paid && date >= start && date <= end
        ? total + Number(row.total || 0)
        : total;
    }, 0);
  };

  const totalPeriodSpend = records.reduce(
    (total, row) => total + customerSpend(row.name), 0
  );

  const configuredModuleStats = {
    Sales: [
      ["Total sales", records.length, "Recorded store sales"],
      ["Completed", countStatus("Completed"), "Completed transactions"],
      ["Pending", countStatus("Pending"), "Awaiting completion"],
      ["Sales value", money(sum("total")), "Combined sales value"]
    ],
    Purchases: [
      ["Total purchases", records.length, "Supplier purchase records"],
      ["Received", countStatus("Received"), "Stock received"],
      ["Pending", countStatus("Pending"), "Awaiting action"],
      ["Purchase value", money(sum("total")), "Combined purchase value"]
    ],
    Customers: [
      ["Total customers", records.length, "Registered profiles"],
      ["Active customers", countStatus("Active"), "Currently active"],
      ["Total orders", sum("orders"), "Orders placed"],
      ["Period spend", money(totalPeriodSpend), `${customerPeriod} customer purchases`]
    ],
    Orders: [
      ["Total orders", records.length, "All order records"],
      ["Processing", countStatus("Processing"), "Being prepared"],
      ["Pending", countStatus("Pending"), "Awaiting action"],
      ["Order value", money(sum("total")), "Combined order value"]
    ],
    Payments: [
      ["Transactions", records.length, "Payment records"],
      ["Successful", countStatus("Successful"), "Completed payments"],
      ["Pending", countStatus("Pending"), "Awaiting confirmation"],
      ["Collected", money(records.filter(r => r.status === "Successful").reduce((n, r) => n + Number(r.amount || 0), 0)), "Successful payments"]
    ],
    Returns: [
      ["Return requests", records.length, "Total requests"],
      ["Requested", countStatus("Requested"), "Awaiting review"],
      ["Approved", countStatus("Approved"), "Approved returns"],
      ["Refund value", money(sum("amount")), "Total requested refunds"]
    ],
    Inventory: [
      ["Stock items", records.length, "Tracked products"],
      ["Available units", sum("available"), "Ready for sale"],
      ["Reserved units", sum("reserved"), "Allocated stock"],
      ["Needs attention", countStatus("Low stock", "Out of stock"), "Replenishment required"]
    ],
    Leads: [
      ["Total leads", records.length, "All captured prospects"],
      ["New leads", countStatus("New"), "Awaiting first contact"],
      ["Qualified leads", countStatus("Qualified"), "Sales-ready prospects"],
      ["High-score leads", records.filter(row => Number(row.score || 0) >= 80).length, "Lead score of 80 or above"]
    ],
    Opportunities: [
      ["Total opportunities", records.length, "All tracked deals"],
      ["Open opportunities", records.filter(row => !["Won", "Lost"].includes(row.status)).length, "Active sales pipeline"],
      ["Won opportunities", countStatus("Won"), "Successfully closed deals"],
      ["Pipeline value", money(sum("amount")), "Total opportunity value"]
    ],
    Customers: [
      ["Total customers", records.length, "Customer profiles"],
      ["Active customers", countStatus("Active"), "Active relationships"],
      ["New customers", countStatus("New"), "Recently added customers"],
      ["Customer value", money(sum("lifetimeValue")), "Combined lifetime value"]
    ],
    Sales: [
      ["Total sales", records.length, "Recorded sales"],
      ["Completed sales", countStatus("Completed"), "Successfully completed"],
      ["Pending sales", countStatus("Pending"), "Awaiting completion"],
      ["Sales value", money(sum("amount")), "Combined sales amount"]
    ],
    "Activities & Follow-ups": [
      ["Total activities", records.length, "Scheduled activities"],
      ["Due today", records.filter(row => row.dueDate === new Date().toISOString().slice(0, 10) && row.status !== "Completed").length, "Follow-ups due today"],
      ["Overdue", countStatus("Overdue"), "Past-due activities"],
      ["Completed activities", countStatus("Completed"), "Finished activities"]
    ]
  }[module] || [];

  const moduleStats = isECommerce ? ({
    Customers: [
      ["Total customers", records.length, "Registered profiles"],
      ["Active customers", countStatus("Active"), "Currently active"],
      ["New customers", countStatus("New"), "Recently registered"],
      ["Orders placed", sum("orders"), "Orders placed"]
    ],
    Orders: [
      ["Total orders", records.length, "All order records"],
      ["Processing", countStatus("Processing"), "Being prepared"],
      ["Pending", countStatus("Pending"), "Awaiting action"],
      ["Shipped", countStatus("Shipped"), "Dispatched orders"]
    ],
    Payments: [
      ["Transactions", records.length, "Payment records"],
      ["Successful", countStatus("Successful"), "Completed payments"],
      ["Pending", countStatus("Pending"), "Awaiting confirmation"],
      ["Failed", countStatus("Failed"), "Unsuccessful payments"]
    ],
    Returns: [
      ["Return requests", records.length, "Total requests"],
      ["Requested", countStatus("Requested"), "Awaiting review"],
      ["Approved", countStatus("Approved"), "Approved returns"],
      ["Received", countStatus("Received"), "Items received"]
    ],
    Inventory: [
      ["Stock items", records.length, "Tracked products"],
      ["Available units", sum("available"), "Ready for sale"],
      ["Reserved units", sum("reserved"), "Allocated stock"],
      ["Needs attention", countStatus("Low stock", "Out of stock"), "Replenishment required"]
    ]
  }[module] || []) : configuredModuleStats;

  return (
    <main className={`ecm-page ecm-dashboard-match ecm-${module.toLowerCase()}`}>
      <div className="ecm-topline">
        <button className="ecm-back" onClick={() => onNavigate?.(`sec:${sector}:Dashboard`)}>← {sector} overview</button>
        <span className="ecm-preview">Preview data · Changes are local</span>
      </div>

      <header className="ecm-heading">
        <div>
          <div className="ecm-kicker">NETRYX {sector.toUpperCase()} / {module.toUpperCase()}</div>
          <h1>{module}</h1>
          <p>{config.description}</p>
        </div>
        <div className="ecm-actions">
          {sector === "Retail" && module === "Sales" && (
            <button className="ecm-btn ecm-btn-primary"
              onClick={() => setShowRetailPayments(true)}>
              Payments & Invoices
            </button>
          )}
          <button className="ecm-btn ecm-btn-secondary" onClick={() => onNavigate?.(`sec:${sector}:${module}Book`)}>Open {module.toLowerCase()} book</button>
          <button className="ecm-btn ecm-btn-secondary" onClick={exportCsv}>↓ Export CSV</button>
          <button className="ecm-btn ecm-btn-primary" onClick={startAdd}>＋ Add {
            ({
              Inventory: "stock item", Sales: "sale", Purchases: "purchase",
              Leads: "lead", Opportunities: "opportunity", Customers: "customer",
              "Activities & Follow-ups": "activity"
            })[module] || module.slice(0, -1) || module
          }</button>
        </div>
      </header>

      {notice && <div className="ecm-notice" role="status">{notice}<button onClick={() => setNotice("")}>Dismiss</button></div>}

      <section className="ecm-summary ecm-module-stats">
        {moduleStats.map(([label, value, hint], index) => (
          <article
            className={`ecm-stat-card ecm-stat-${index + 1} ecm-clickable-kpi ${activeKpi === label ? "ecm-kpi-active" : ""}`}
            key={label}
            role="button"
            tabIndex={0}
            aria-pressed={activeKpi === label}
            onClick={() => {
              setActiveKpi(current => current === label ? "" : label);
              setFilter("All");
              setSearch("");
            }}
            onKeyDown={e => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                e.currentTarget.click();
              }
            }}
          >
            <div className="ecm-stat-top">
              <span>{label}</span>
              <i>{["↗", "✓", "◷", "•"][index]}</i>
            </div>
            <strong>{value}</strong>
            <small>{hint}</small>
          </article>
        ))}
      </section>

      <section className="ecm-panel ecm-module-panel">
        <div className="ecm-toolbar ecm-module-toolbar">
          <input aria-label={`Search ${module}`} value={search} onChange={event => setSearch(event.target.value)} placeholder={`Search ${module.toLowerCase()}...`} />
          <select aria-label="Filter by status" value={filter} onChange={event => setFilter(event.target.value)}>
            <option value="All">All statuses</option>
            {statusOptions.map(status => <option key={status}>{status}</option>)}
          </select>
          {module === "Customers" && sector === "Retail" && (
            <div className="ecm-period-switch" role="group" aria-label="Customer spending period">
              {["Weekly", "Monthly"].map(period => (
                <button
                  type="button"
                  key={period}
                  className={customerPeriod === period ? "active" : ""}
                  onClick={() => setCustomerPeriod(period)}
                >
                  {period}
                </button>
              ))}
            </div>
          )}
          {activeKpi && <button type="button" className="ecm-btn ecm-btn-secondary"
            onClick={() => setActiveKpi("")}>Clear: {activeKpi} ×</button>}
          <span className="ecm-result-count">{visible.length} records</span>
        </div>

        <div className="ecm-table-scroll">
          <table className="ecm-table ecm-module-table">
            <thead><tr>
              {moduleFields.map(field => <th key={field}>{config.labels[field] || field}</th>)}
              <th>Actions</th>
            </tr></thead>
            <tbody>
              {visible.map(row => <tr key={row.id}>
                {moduleFields.map(field => <td key={field}>
                  {field === "status"
                    ? <span className={`ecm-status ${String(row[field]).toLowerCase().replaceAll(" ", "-")}`}>{row[field]}</span>
                    : field === "periodSpend" && module === "Customers"
                      ? money(customerSpend(row.name))
                      : ["price", "spent", "total", "amount"].includes(field)
                        ? money(row[field])
                        : row[field] || "—"}
                </td>)}
                <td><div className="ecm-row-actions">
                  <button onClick={() => startEdit(row)}>Edit</button>
                  {row.status && <button onClick={() => advanceStatus(row)}>Update status</button>}
                </div></td>
              </tr>)}
              {!visible.length && <tr><td colSpan={moduleFields.length + 1} className="ecm-empty">No matching records. Change your search or add a record.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      {editing !== null && <div className="ecm-modal-backdrop" onMouseDown={event => {
        if (event.target === event.currentTarget) setEditing(null);
      }}>
        <form className="ecm-modal" onSubmit={save}>
          <div className="ecm-modal-heading">
            <div><span className="ecm-kicker">{module.toUpperCase()}</span><h2>{editing === "new" ? "Add record" : "Edit record"}</h2></div>
            <button type="button" onClick={() => setEditing(null)} aria-label="Close">×</button>
          </div>
          <div className="ecm-form-grid">
            {moduleFields.map(field => <label key={field}>
              <span>{config.labels[field] || field}</span>
              {field === "status" ? (
                <select value={form[field] || ""} onChange={event => setForm(current => ({ ...current, [field]: event.target.value }))}>
                  <option value="">Select status</option>
                  {(STATUS_NEXT[module] || []).map(status => <option key={status}>{status}</option>)}
                </select>
              ) : (
                <input
                  required={["name", "sku", "product", "customer", "order", "email", "lead", "opportunity", "sale", "activity"].includes(field)}
                  type={["price", "spent", "orders", "total", "amount", "stock", "available", "reserved", "reorder", "score", "probability", "lifetimeValue", "items"].includes(field) ? "number" : ["date", "dueDate", "closeDate"].includes(field) ? "date" : "text"}
                  value={form[field] ?? ""}
                  onChange={event => setForm(current => ({ ...current, [field]: event.target.value }))}
                  placeholder={`Enter ${config.labels[field] || field}`}
                />
              )}
            </label>)}
          </div>
          <div className="ecm-modal-actions">
            {editing !== "new" && (
              <button
                type="button"
                className="ecm-btn ecm-delete"
                onClick={() => {
                  const record = records.find(item => item.id === editing);
                  if (!record || !window.confirm("Delete this record from the preview?")) return;
                  setRecords(current => current.filter(item => item.id !== editing));
                  setEditing(null);
                  setNotice("Record deleted from this preview.");
                }}
              >
                Delete record
              </button>
            )}
            <button type="button" className="ecm-btn ecm-btn-secondary" onClick={() => setEditing(null)}>Cancel</button>
            <button type="submit" className="ecm-btn ecm-btn-primary">Save changes</button>
          </div>
        </form>
      </div>}
    </main>
  );
}
