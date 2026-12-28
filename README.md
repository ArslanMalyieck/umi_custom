# UMI Custom

Consolidated Frappe/ERPNext custom application for the UMI system (`umi.metadaftr.com`).

This app collects the production customizations that were previously applied directly
in the `erpnext`, `ksa_compliance` and `frappe` source trees, plus all database-level
customizations from the production backup, into one maintainable application.

## Tested Versions

| Component | Version |
| --- | --- |
| Frappe | 15.83.0 |
| ERPNext | 15.66.0 |
| KSA Compliance | 0.55.3 |
| Genie | 0.0.1 |
| Frappe WhatsApp | 1.0.7 |
| Python | 3.12+ |
| MariaDB | 10.11+ |

`hrms` and `payments` were present in the provided apps zip but were not installed on the
production site and are not required by this app.

## Included Customizations

### Database fixtures

- **99 Custom Fields** — 61 existing production custom fields plus 38 fields that were
  previously added directly to standard app source JSON. The converted fields are
  removed from `DocField` by `before_install` and recreated as Custom Fields so existing
  database columns and values are preserved:
  - `Address`: `address_in_arabic`
  - `Opening Invoice Creation Tool Item`: `invoice_date`, `supplier_invoice_no`
  - `Sales Order`: `type`, `attn`, `agreement_amount`, `agreement_amount_in_company_currency`
  - `Sales Order Item`: `project_name`, `section_break_is8a`, `finished_pax`,
    `attribute_grade`, `attribute_length`, `pcs`, `steel_mill`, `weightmeter_kg`,
    `order_qty`, `cif_filo_jeddah_unit_price`, `custom_duty`, `conversion_fee`,
    `specification`, `unit_weight`, `qty_per_bundle`, `total_bundles`, `remarks`,
    `attribute_raw_material`
  - `Company`: `company_name_in_arabic`
  - `Delivery Note`: `destination`
  - `Delivery Note Item`: `quantity_per_bundle`, `total_bundles`
  - `Item`: `custom_quantity_per_bundle`
  - `Purchase Receipt Item`: `quantity_per_bundle`, `total_bundles`
  - `Stock Entry Detail`: `item_weight_details_section`, `weight_per_unit`,
    `total_weight`, `weight_uom`, `quantity_per_bundle`, `total_bundles`
- **177 Property Setters** — production field visibility, layout, naming-series,
  ZATCA fields, rounded-total, in-list-view, default print format and field-order
  customizations, plus the source-level field property changes:
  - `Purchase Invoice.bill_no`: `reqd = 1`
  - `Delivery Note Item.total_weight`: `read_only = 0`
  - `Purchase Receipt Item.expense_account`: `allow_on_submit = 1`, `ignore_user_permissions = 1`
- **12 Client Scripts** — PO item tax template handling, Stock Entry/Delivery Note
  bundle calculations, list-view status badges for Purchase Receipt, Payment Entry,
  Sales Invoice, Purchase Invoice, Sales Order, Purchase Order, and Genie ticket log
  buttons/synchronization.
- **1 Server Script** — disabled Purchase Receipt workflow notification script
  preserved as-is from production.
- **244 Custom DocPerm rows** — production document permission overrides.
- **8 custom roles** — `Purchase Order User`, `Finance Manager`, `Deputy CEO`,
  `Inbound Clerk`, `Supply Chain`, `Accountant UMI`, `CEO`, `Finance Supervisor`.
- **6 custom reports** — 5 Custom Report Builder reports and 1 Report Builder report.
- **14 custom print formats** — all UMI/custom print formats including
  `UMI (Sales Invoice New)`, `UMI Sales Print Format`, `UMI Purchase Order`,
  `Proforma Print UMI`, `UMI journal Entry Template`, `Stock Delivery`,
  `Delivery Note UMI`, `UMI Purchase Invoice`, `Test2`, `Purchase Receipt UMI`,
  `Purchase Voucher UMI`, `UMI-PO-202500530`,
  `United Metal Industry Company(Bill)` and `UMI Sales Bill`.
- **11 Workflows** — 22 workflow states, 6 workflow action masters and 147
  transitions for Purchase Order, Purchase Invoice, Sales Order, Sales Invoice,
  Payment Entry and Purchase Receipt approvals.
- **12 custom notifications** — approval and email notifications for Sales Order,
  Sales Invoice, Purchase Order, Purchase Invoice, Purchase Receipt and Payment Entry.
  The two standard notifications from ERPNext are not overwritten.
- **Other configuration fixtures** — 2 email templates, UMI Letterhead, Terms and
  Conditions (`Balance Payment`), ZATCA workspace custom HTML block, 4 document
  naming rules, translation (`Sales Order` -> `Proforma Invoice`), 9 custom
  workspaces and 30 custom number cards.

### App Script Reports (moved from ERPNext source)

Packaged under module **UMI Custom**:

- `Advanced Cash Flow`
- `Detailed Cash Flow`
- `Merged Transaction Report`
- `Test Report`
- `UMI VAT Summery`
- `VAT Summery report`
- `VAT UMI Summary`
- `aw Material Landed Cost Breakdown`
- `Raw Material Landed Cost Breakdown`

### Custom DocTypes (moved from ERPNext source)

Packaged under module **UMI Custom**:

- `Cash Flow Mapper`
- `Cashflow Account Mapping Row`
- `Tax Payment`
- `UMI Stock Import`
- `Invoice Type`

### Source-level overrides moved to `umi_custom`

- **Sales Invoice QR Code** — `Attach QR Code` button on Sales Invoice and
  `umi_custom.overrides.sales_invoice.create_qr_code` API (uses Company
  `company_name_in_arabic`, VAT number, date/time, invoice amount and VAT amount).
- **Sales Order agreement amount JS** — `agreement_amount`,
  `agreement_amount_in_company_currency` and `conversion_rate` synchronization.
- **Opening Invoice Creation Tool** — `UmiOpeningInvoiceCreationTool` override
  passes invoice date/supplier invoice number to `po_no`/`po_date` for Sales and
  `bill_no`/`bill_date` for Purchase invoices.
- **Stock Ledger report** — `report_override` hook to the production report code
  with `Weight (Kg)` column (`weight_in_kg`) and `add_total_row = 1`.
- **KSA Compliance** —
  - `UmiSalesInvoiceAdditionalFields` overrides `before_cancel` to alert instead
    of throwing, and uses the production e-invoice XML template where subtotal
    `TaxAmount` is `invoice.total_taxes_and_charges`.
  - `prevent_cancellation_of_sales_invoice` patched on request to alert instead
    of throwing.
  - `Sales Invoice Additional Fields` System Manager DocPerm restored to full
    create/write/submit/cancel/amend/delete permissions.
- **Standard overrides applied by `install.py` after install/migrate**:
  - `Stock Ledger` report `add_total_row = 1`
  - `Financial Reports` workspace links/content restored to production snapshot
  - `Buying` dashboard restored with `undefined of Amend` number card and
    `is_default = 0`

## Repository Structure

```text
umi_custom/
├── umi_custom/
│   ├── hooks.py
│   ├── install.py
│   ├── modules.txt
│   ├── data/
│   │   ├── source_fields.json
│   │   ├── standard_docperms.json
│   │   └── standard_overrides.json
│   ├── fixtures/
│   │   ├── custom_field.json
│   │   ├── property_setter.json
│   │   ├── client_script.json
│   │   ├── server_script.json
│   │   ├── custom_docperm.json
│   │   ├── role.json
│   │   ├── report.json
│   │   ├── print_format.json
│   │   ├── workflow.json
│   │   ├── workflow_state.json
│   │   ├── workflow_action_master.json
│   │   ├── notification.json
│   │   ├── email_template.json
│   │   ├── letter_head.json
│   │   ├── terms_and_conditions.json
│   │   ├── custom_html_block.json
│   │   ├── document_naming_rule.json
│   │   ├── translation.json
│   │   ├── workspace.json
│   │   └── number_card.json
│   ├── overrides/
│   │   ├── ksa.py
│   │   ├── opening_invoice_creation_tool.py
│   │   ├── report.py
│   │   └── sales_invoice.py
│   ├── overrides_reports/
│   │   └── stock_ledger.py
│   ├── public/js/
│   │   ├── sales_invoice.js
│   │   └── sales_order.js
│   ├── templates/
│   │   └── ksa_e_invoice.xml
│   └── umi_custom/
│       ├── doctype/ ...
│       └── report/ ...
├── pyproject.toml
├── README.md
└── license.txt
```

## Installation (fresh site)

Install base apps first (Frappe, ERPNext, KSA Compliance, Genie, Frappe WhatsApp), then:

```bash
bench get-app umi_custom
bench --site <SITE> install-app umi_custom
bench --site <SITE> migrate
bench build --app umi_custom
bench --site <SITE> clear-cache
```

## Migration from the production backup

Always take a full database + files backup first.

1. **Deploy clean base app versions** (do not run `migrate` before installing `umi_custom`):
   - frappe `15.83.0`
   - erpnext `15.66.0`
   - ksa_compliance `0.55.3`
   - genie `0.0.1`
   - frappe_whatsapp `1.0.7`
2. Remove/avoid the old direct modifications that were previously made in
   `erpnext`, `frappe` (Address `address_in_arabic`) and `ksa_compliance`.
3. Restore the production database backup (and files/private files if available).
4. Install `umi_custom`:
   ```bash
   bench --site <SITE> install-app umi_custom
   ```
   `before_install` removes the old source `DocField` rows for the 38 converted
   fields and claims the moved DocTypes/Reports under module `UMI Custom`.
5. Migrate and build:
   ```bash
   bench --site <SITE> migrate
   bench build --app umi_custom
   bench --site <SITE> clear-cache
   bench restart
   ```
6. Verify the checklist below.

## Verification Checklist

- `bench --site <SITE> list-apps` includes `umi_custom`
- Custom Fields = 99 (61 existing + 38 converted)
- Property Setters = 177 (+ any auto-created standard setter)
- Client Scripts = 12, Server Script = 1 (disabled)
- Custom DocPerm = 244, custom roles = 8
- Workflows = 11, Workflow States = 22, Workflow Action Masters = 6
- Custom Notifications = 12, custom Number Cards = 30
- Custom print formats = 14
- Non-standard reports = 6; UMI Custom packaged reports = 9; custom DocTypes = 5
- `Stock Ledger` report includes `Weight (Kg)` and `add_total_row = 1`
- `Financial Reports` workspace has 24 links; `Buying` dashboard has `undefined of Amend`
- `Sales Invoice` has `Attach QR Code` button; Sales Invoice Additional Fields uses
  `UmiSalesInvoiceAdditionalFields` and KSA cancel patch is active
- Existing source-field data is preserved after conversion (`DocField` removed for
  converted fields, `Custom Field` present, old table columns unchanged)

## License

MIT
