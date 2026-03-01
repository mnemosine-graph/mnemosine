# Admin UI smoke tests

# Root redirects / serves index.html
GET {{base_url}}/admin
HTTP 200
Content-Type: text/html

# SPA fallback returns index.html for unknown paths
GET {{base_url}}/admin/nonexistent
HTTP 200
Content-Type: text/html
