# Netryx

Netryx is a Frappe application for tenant administration and workflow management.

## Development

Start the Tenant Admin Vite preview with:

```sh
cd tenant-admin-ui
npm ci
npm run dev
```

The preview is at `http://localhost:6787/` and proxies API, login, asset, and
file requests to an existing Frappe server at `http://localhost:8000`.
The Frappe server and its existing site must be running first.

Build production assets for Frappe with `npm run build`. The Frappe site serves
the application at `/tenant` after Netryx is installed on that site and the
signed-in user has a tenant role.
