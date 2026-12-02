# Process design and UAT
## Business requirement
A textile operation must translate a sales order into procurement demand, consume raw materials, release only inspected finished goods, invoice and dispatch, and retain a traceable movement and audit ledger. A failed transition must not leave partial stock changes.

| Simulation module | SAP process analogy | Ownership |
|---|---|---|
| Procurement | MM purchase requisition, PO and goods receipt | procurement / warehouse |
| Inventory | MM material master, stock movement | warehouse |
| Production | PP BOM, material requirements, production order | production |
| Sales & delivery | SD sales order, billing and delivery | sales / warehouse |
| Finance | FI payable / receivable concepts | finance |
| Quality | QM inspection and rejection | quality |
| Administration | Role enforcement and traceability | admin |
| Analytics | Transaction-derived KPIs | all authenticated roles |

```mermaid
flowchart LR
 A[Sales order] --> B[BOM shortage calculation]
 B --> C[Request / approved PO]
 C --> D[Goods receipt]
 D --> E[Production consumes materials]
 B --> E
 E --> F{Quality inspection}
 F -->|Pass| G[Finished stock]
 F -->|Reject| H[Quality hold]
 G --> I[Invoice]
 I --> J[Dispatch and delivery]
 I --> K[Record customer payment]
 D --> L[Record supplier payment]
```

Database relationships: Supplier 1:N Material; Material N:M Material through BOM; SalesOrder 1:N Purchase; SalesOrder 1:1 Production, Invoice and Delivery; Production 1:1 Inspection; Material 1:N StockMovement. Audit links actor role, action, reference and UTC creation time. SQLAlchemy session commits each business transition and rolls back on failure. Stock movements use conditional updates; PostgreSQL row locks protect state transitions. Integer units prevent rounding of quantities; invoice money uses integer paise with a BIGINT column.

## UAT scenarios (planned; manual results not fabricated)
| ID | Action | Expected |
|---|---|---|
| UAT-01 | 1,000 T-shirts | Request 100,000 g of cotton, consume 200,000 g and 5,000 m thread, bill ₹350,000 at ₹350 per piece |
| UAT-02 | Receive before approval or repeat receipt | 409; no extra stock |
| UAT-03 | Start before receipt | 409 |
| UAT-04 | Accept 999, reject 1 | Quality hold; invoice blocked |
| UAT-05 | Sales attempts procurement | 403 |
| UAT-06 | Two planned orders exceed available stock | Second production rejected, partial movements rolled back |
| UAT-07 | Mark delivered before dispatch | Rejected |
| UAT-08 | Inspect audit and reconcile material movements | Ledger reconciles; admin sees actor/action records |

Record date, tester alias, actual result and supporting screenshot in a GitHub issue after manually exercising each case. Never put real payroll, supplier, customer or employee data into this public demo.
