# Metrics Dictionary

Every number in the UI must be traceable to a definition here.
If a number is not in this file, the UI may not display it.

**Period semantics:** all ranges use Tashkent days (`Asia/Tashkent`, UTC+5, no DST).
`from` is inclusive at 00:00:00 local, `to` is inclusive through 23:59:59 local, converted to UTC for querying.

**Quantities:** quantities in these formulas (`quantity`, `returned_quantity`) are whole packs
(`pachka`); prices and costs are per pack. Product `pack_size` records how many items are inside
one pack for display.

---

## 1. Revenue (net) — `revenue_net`

```
sum(completed_sales.total_amount in period)
  - sum(returns.total_amount in period)
```

Accrual basis: revenue is recognised when the sale completes, **including unpaid debt**. It is not
cash received. Returns subtract in the period they happen, not the period of the original sale.

**Not** net profit. Never label it "foyda".

## 2. Sales count — `sales_count`

Count of sales with status `completed`, `returned_partially`, `returned` created in the period.
Fully returned sales still count as sales; their value is removed by the revenue formula above.

## 2a. Customers in the period — `customers_count`

```
count(distinct sale.customer_id) over sales in period where customer_id is not null
```

Walk-in retail sales are not customers and are excluded. The figure appears on the **Mijozlar**
metric card and as **Mijozlar soni** in the Excel `Xulosa` sheet.

## 3. Gross profit — `gross_profit`

```
sum over sale items in period: (line_total - line_discount) - (returned_quantity * unit_cost_snapshot)
minus the same expression for return items in the period
```

- Uses the **manually confirmed cost snapshot** stored on each sale item. No FIFO, no average cost.
- Returns reverse profit using the original cost snapshot, not the current cost.
- Displayed with a subtitle: "Siz kiritgan tannarx asosida" (based on the cost you entered).

## 4. Cost coverage — `cost_coverage_pct`

```
lines_with_cost_gt_zero / total_lines * 100
```

If below 100%, gross profit is shown with a warning badge. Below 60%, the UI shows
"Tannarx to'liq kiritilmagan" and the profit value is visually de-emphasised.

## 5. Cash received — `cash_received`

```
sum(payments.method = cash) - sum(payment_reversals.method = cash) - sum(refunds.method = cash)
```

Cash refunds subtract. Debt reduction from a return is **not** cash movement.

## 6. Card received — `card_received`

Same formula with `method = card`.

## 7. Receivables (customer debt) — `receivables`

```
sum(sale.total_amount - sale.paid_amount - sale.refunded_amount) over sales with outstanding > 0
```

Point-in-time value (not period-bound). Equals the sum of per-customer balances. Dashboard shows
current value plus "added this period" (`new_debt`) and "collected this period" (`debt_collected`).

## 8. Stock value — `stock_value_cost` and `stock_value_retail`

```
stock_value_cost   = sum(balance.quantity * product.cost_price)
stock_value_retail = sum(balance.quantity * product.retail_price)
```

Both are always shown labelled separately. Never present a single unlabelled "stock value".

## 9. Low stock — `low_stock_count`

Products where `balance.quantity <= product.min_stock` and `min_stock > 0` and not archived.

## 10. Top products — `top_products`

Ranked by quantity (`top_by_qty`) and by revenue (`top_by_revenue`), computed from sale item
snapshots minus returned quantities, within the period. Default limit 10.

## 11. Average sale value — `avg_sale_value`

`revenue_net / sales_count`, guarded against zero division.

## 12. Retail vs wholesale mix (v1.1)

Grouped by `sale_item.pricing_mode`: `retail` / `wholesale` + `tier` / `custom`.
Reported as both revenue and quantity share. Not in v0.1 UI; the data is already stored.

## 13. Slow-moving products (v1.1)

Products with `balance.quantity > 0` and zero sold quantity in the last **30 days** (configurable).
Stored nothing; computed on demand. Explicitly a heuristic, labelled as such.

---

## Reconciliation invariants (tested in CI)

1. `receivables == sum(customer.balance)` at all times.
2. `revenue_net` over all time `== sum(sale totals) - sum(return totals)` computed row by row.
3. For any single sale: `paid + refunded + outstanding == total_amount`.
4. `stock_balance.quantity == sum(stock_movement.quantity_delta)` per product.
5. Dashboard numbers for a period equal the sum of the underlying list screens for that period.

If any invariant fails, that is a **P0** defect, not a rounding quirk.
