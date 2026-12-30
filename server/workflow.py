"""Fixed CSV workload shared by the sandbox judge and the local runner."""

import csv
import io


def normalize(source, row_policy):
    reader = csv.DictReader(io.StringIO(source))
    if reader.fieldnames != ["item", "amount"]:
        raise ValueError("CSV header must contain item, amount")
    output = []
    for row in reader:
        item = (row["item"] or "").strip()
        try:
            amount = int(row["amount"] or "")
            if not item or amount < 0:
                raise ValueError("Invalid item or amount")
        except ValueError:
            if row_policy == "skip":
                continue
            if row_policy == "keep":
                output.append((item, row["amount"]))
                continue
            raise
        output.append((item, amount))
    return output
