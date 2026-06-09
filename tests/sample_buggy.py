"""
sample_buggy.py
===============
Intentionally broken / smelly Python code used to demonstrate the analyzer.
Contains: unused variables, infinite loops, dead code, inefficient patterns,
magic numbers, missing docstrings, and more.
"""

import os
import sys
import json          # imported but never used
import re            # imported but never used


MAX_RETRIES = 3


# ─────────────────────────────────────────────────────────────────────────────
# 1. Unused variables
# ─────────────────────────────────────────────────────────────────────────────

def calculate_total(items, tax_rate):
    subtotal = sum(items)
    discount = 0.10           # never used
    tax      = subtotal * tax_rate
    total    = subtotal + tax
    debug_str = f"items={items}"  # never used
    return total


# ─────────────────────────────────────────────────────────────────────────────
# 2. Infinite loop + range(len()) anti-pattern
# ─────────────────────────────────────────────────────────────────────────────

def process_queue(queue):
    while True:               # no break or return
        item = queue.pop(0)
        print(item)


def double_items(data):
    result = []
    for i in range(len(data)):         # should use enumerate or direct iteration
        result.append(data[i] * 2)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 3. Dead code
# ─────────────────────────────────────────────────────────────────────────────

def fetch_user(user_id):
    if user_id <= 0:
        return None
        print("Invalid ID")       # unreachable
    data = {"id": user_id, "name": "Alice"}
    return data
    data["extra"] = True           # unreachable


def never_called_helper(x):       # defined but never called
    return x ** 2


# ─────────────────────────────────────────────────────────────────────────────
# 4. String concatenation in a loop (O(n²))
# ─────────────────────────────────────────────────────────────────────────────

def build_report(lines):
    report = ""
    for line in lines:
        report += "\n"            # O(n²) — should use list + join
    return report


# ─────────────────────────────────────────────────────────────────────────────
# 5. Mutation during iteration
# ─────────────────────────────────────────────────────────────────────────────

def remove_negatives(numbers):
    for n in numbers:
        if n < 0:
            numbers.remove(n)     # mutating while iterating!
    return numbers


# ─────────────────────────────────────────────────────────────────────────────
# 6. Quadratic nested loop (O(n²))
# ─────────────────────────────────────────────────────────────────────────────

def find_duplicates(data):
    duplicates = []
    for i in range(len(data)):
        for j in range(len(data)):
            if i != j and data[i] == data[j]:
                if data[i] not in duplicates:
                    duplicates.append(data[i])
    return duplicates


# ─────────────────────────────────────────────────────────────────────────────
# 7. Magic numbers
# ─────────────────────────────────────────────────────────────────────────────

def apply_discount(price, tier):
    if tier == 1:
        return price * 0.85     # what does 0.85 mean?
    elif tier == 2:
        return price * 0.70     # 70% — magic!
    elif tier == 3:
        return price * 0.50
    return price


# ─────────────────────────────────────────────────────────────────────────────
# 8. Deep nesting (if inside if inside if...)
# ─────────────────────────────────────────────────────────────────────────────

def validate_order(order):
    if order:
        if "items" in order:
            if len(order["items"]) > 0:
                if "address" in order:
                    if order["address"]:
                        if "payment" in order:
                            return True
    return False


# ─────────────────────────────────────────────────────────────────────────────
# 9. Redundant boolean comparisons
# ─────────────────────────────────────────────────────────────────────────────

def is_active(user):
    if user["active"] == True:        # should be: if user["active"]:
        return True
    if user["banned"] == False:       # should be: if not user["banned"]:
        return True
    return False


# ─────────────────────────────────────────────────────────────────────────────
# 10. Bare except
# ─────────────────────────────────────────────────────────────────────────────

def load_config(path):
    try:
        with open(path) as f:
            return json.load(f)
    except:                           # catches EVERYTHING including Ctrl-C!
        return {}


# ─────────────────────────────────────────────────────────────────────────────
# 11. Open without context manager
# ─────────────────────────────────────────────────────────────────────────────

def read_data(filepath):
    f = open(filepath)                # no context manager
    content = f.read()
    f.close()
    return content


# ─────────────────────────────────────────────────────────────────────────────
# 12. List membership on large literal (should use set)
# ─────────────────────────────────────────────────────────────────────────────

def is_supported_format(ext):
    return ext in [".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff"]


# ─────────────────────────────────────────────────────────────────────────────
# 13. Long function (code smell)
# ─────────────────────────────────────────────────────────────────────────────

def process_everything(data, config, options, mode, debug, verbose, retry):
    """This function does way too many things."""
    step1 = None
    step2 = None
    step3 = None
    step4 = None
    step5 = None
    step6 = None
    step7 = None
    step8 = None
    step9 = None
    step10 = None
    step11 = None
    step12 = None
    step13 = None
    step14 = None
    step15 = None
    step16 = None
    output = []

    # Simulate many operations
    for item in data:
        step1 = item
        step2 = step1
        step3 = step2
        step4 = step3
        step5 = step4
        step6 = step5
        step7 = step6
        step8 = step7
        step9 = step8
        step10 = step9
        step11 = step10
        step12 = step11
        step13 = step12
        step14 = step13
        step15 = step14
        step16 = step15
        output.append(step16)

    return output


if __name__ == "__main__":
    print("Sample buggy code loaded.")
