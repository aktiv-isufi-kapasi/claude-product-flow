# Database checks

Run with `psql -d <db>` on the copy. Read-only unless marked.

## Current version

```sql
SELECT latest_version FROM ir_module_module WHERE name = 'base';
```
`17.0.1.3` → series `17.0`.

## Edition

```sql
SELECT name, license FROM ir_module_module
 WHERE state = 'installed' AND license LIKE 'OEEL%';
```
Any row means Enterprise modules are installed (`OEEL-1`): OpenUpgrade does not apply.

## Installed modules

```sql
SELECT name, author, latest_version FROM ir_module_module
 WHERE state = 'installed' ORDER BY name;
```
Sort by author: Odoo S.A. (standard), Odoo Community Association (OCA), other (third-party or custom).
Check each standard module on the step's coverage page.

## Neutralise (writes, on the copy only)

```
<odoo-bin of the copy's current version> neutralize -c <config> -d <copy>
```
then
```sql
UPDATE ir_cron SET active = false;
DELETE FROM ir_mail_server;
```
`neutralize` alone leaves scheduled jobs and outgoing mail servers in place.
On versions without the `neutralize` command, run only the two statements above.

## Baseline

Record before the first step, compare after every step. Leave out any query whose
table does not exist (the module is not installed).

```sql
SELECT 'partners', count(*) FROM res_partner
UNION ALL SELECT 'users', count(*) FROM res_users
UNION ALL SELECT 'products', count(*) FROM product_product
UNION ALL SELECT 'sale orders', count(*) FROM sale_order
UNION ALL SELECT 'sale order lines', count(*) FROM sale_order_line
UNION ALL SELECT 'purchase orders', count(*) FROM purchase_order
UNION ALL SELECT 'stock moves (done)', count(*) FROM stock_move WHERE state = 'done'
UNION ALL SELECT 'journal entries (posted)', count(*) FROM account_move WHERE state = 'posted'
UNION ALL SELECT 'attachments', count(*) FROM ir_attachment;
```

Money and quantity totals that must not move:

```sql
SELECT 'sale total', round(sum(amount_total), 2) FROM sale_order WHERE state IN ('sale', 'done')
UNION ALL SELECT 'posted debit', round(sum(debit), 2) FROM account_move_line l
   JOIN account_move m ON m.id = l.move_id WHERE m.state = 'posted'
UNION ALL SELECT 'posted credit', round(sum(credit), 2) FROM account_move_line l
   JOIN account_move m ON m.id = l.move_id WHERE m.state = 'posted'
UNION ALL SELECT 'stock on hand', round(sum(quantity), 2) FROM stock_quant q
   JOIN stock_location sl ON sl.id = q.location_id WHERE sl.usage = 'internal';
```

Column names can change between versions (e.g. `stock_quant.quantity`). If a query fails
after a step, look up the new column in that version's source and compare the same meaning.
Add project-specific checks the user cares about (e.g. a custom model's record count).
