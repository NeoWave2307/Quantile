"""DynamoDB helpers. Numbers come back as int/float, not Decimal."""
import threading
from decimal import Decimal

import boto3

from . import config

_local = threading.local()      # boto3 resources must not be shared between threads


def table(key):
    if not hasattr(_local, "db"):
        _local.db = boto3.session.Session(region_name=config.AWS_REGION).resource("dynamodb")
    return _local.db.Table(config.TABLES[key])


def plain(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [plain(x) for x in v]
    return v


def dec(v):
    """boto3 rejects float: store numbers as Decimal."""
    return Decimal(str(v)) if isinstance(v, float) else v


def get(name, **key):
    """One item by its full key, or None."""
    item = table(name).get_item(Key=key, ConsistentRead=True).get("Item")
    return plain(item) if item else None


def _all(call, kw):
    """Follow pagination: one call returns at most 1 MB."""
    items = []
    while True:
        r = call(**kw)
        items += r["Items"]
        if "LastEvaluatedKey" not in r:
            return plain(items)
        kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]


def query(name, **kw):
    return _all(table(name).query, kw)


def scan(name, **kw):
    return _all(table(name).scan, kw)


def semester_closed():
    state = get("state", pk=f"SEMESTER#{config.SEMESTER_ID}", sk="STATE")
    if state is None:
        raise RuntimeError("Semester state item is missing: run scripts/dynamo_load.py")
    return bool(state["closed"])
