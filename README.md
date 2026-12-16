# tap-sage-200

Singer tap for Sage 200 Standard and Professional through Sage's Columbus API, built with the Hotglue Singer SDK. It reads the same config as `target-sage-200`, so one Sage 200 connection serves both directions.

## Config

`client_id`, `client_secret`, `refresh_token` and `access_token` are secrets.

| Key | Required | Description |
|---|---|---|
| `client_id`, `client_secret` | Yes | Sage ID application credentials |
| `refresh_token` | Yes | Sage ID refresh token. Sage rotates it on every refresh; the tap writes the new one back to the config file |
| `access_token`, `expires_in` | No | Reused while `expires_in` (epoch seconds) is more than two minutes away |
| `site_id`, `company_id` | Yes | Sent as `X-Site` and `X-Company` |
| `is_professional` / `is_standard` | No | Selects the API root. Professional by default |
| `base_url` | No | Overrides the API root |
| `start_date` | No | Earliest receipt transaction date. Default `2000-01-01T00:00:00Z` |
| `receipt_lookback_days` | No | Days of receipts re-read before the bookmark to catch late allocations. Default 30 |

## Streams

| Stream | Replication | Notes |
|---|---|---|
| `customers`, `suppliers` | Full table | With `main_address` and `contacts` expanded |
| `nominal_codes` | Full table | One row per reference, cost centre and department |
| `nominal_report_categories` | Full table | Income vs expense categories for nominal codes |
| `tax_codes`, `cost_centres`, `departments` | Full table | |
| `sales_receipts` | Incremental on `transaction_date` | Customer receipts with `allocation_session_items`: the invoices each receipt settled and how much went to each |

## Usage

```bash
uv venv --python 3.10 --seed .venv
uv pip install --python .venv/bin/python -e .
.venv/bin/tap-sage-200 --config config.json --discover > catalog.json
.venv/bin/tap-sage-200 --config config.json --catalog catalog.json
```
