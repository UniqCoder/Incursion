"""Fixed CSV workload shared by the sandbox judge and the local runner."""

import csv
import io


def _normalize_headers(fieldnames, header_mode):
    if fieldnames is None:
        raise ValueError("CSV header is missing")
    if header_mode == "strict":
        if fieldnames != ["item", "amount"]:
            raise ValueError("CSV header must contain item, amount")
        return "item", "amount"
    cleaned = [name.strip().lower() for name in fieldnames]
    if header_mode == "case_insensitive":
        if cleaned != ["item", "amount"]:
            raise ValueError("CSV header must match item, amount ignoring case and spaces")
        return fieldnames[0], fieldnames[1]
    if header_mode == "remap_sku":
        if cleaned != ["sku", "cost"]:
            raise ValueError("CSV header must be sku, cost for SKU remapping")
        return fieldnames[0], fieldnames[1]
    raise ValueError("Unsupported header mode")


def normalize(
    source,
    row_policy,
    *,
    trim_items=True,
    header_mode="strict",
    amount_rule="nonnegative",
):
    reader = csv.DictReader(io.StringIO(source))
    item_key, amount_key = _normalize_headers(reader.fieldnames, header_mode)
    output = []
    for row in reader:
        raw_item = row[item_key] or ""
        item = raw_item.strip() if trim_items else raw_item
        raw_amount = (row[amount_key] or "").strip() if trim_items else (row[amount_key] or "")
        try:
            try:
                amount = int(raw_amount)
            except ValueError:
                raise ValueError(f"The amount {raw_amount.strip()!r} is not a whole number") from None
            invalid_amount = (
                amount < 0 if amount_rule == "nonnegative"
                else amount <= 0 if amount_rule == "positive"
                else False if amount_rule == "allow_negative"
                else True
            )
            if not item.strip() or invalid_amount:
                raise ValueError("Invalid item or amount")
        except ValueError:
            if row_policy == "skip":
                continue
            if row_policy == "keep":
                output.append((item, row[amount_key]))
                continue
            raise
        output.append((item, amount))
    return output
