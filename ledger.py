"""Join frozen asset inventory snapshots and synthetic agent health evidence."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys


def check(records, feeds):
    schemas = {
        "inventory": {"id","asset","minute","category","enrolled","required_config","active"},
        "health": {"id","asset","minute","config"},
    }
    for feed, rows in (("inventory",records),("health",feeds)):
        if not isinstance(rows,list):
            raise ValueError("feeds must be lists")
        seen_ids, seen_slots = set(), set()
        for r in rows:
            if not isinstance(r,dict) or set(r) != schemas[feed]:
                raise ValueError(f"bad {feed} record schema")
            fields = ("id","asset","category") if feed=="inventory" else ("id","asset")
            if any(not isinstance(r[k],str) or not r[k].strip() for k in fields):
                raise ValueError(f"empty {feed} ID, asset, or category")
            quantities = ("minute","enrolled","required_config") if feed=="inventory" else ("minute","config")
            if any(type(r[k]) is not int or r[k] < 0 for k in quantities):
                raise ValueError(f"invalid {feed} minute or version")
            if feed=="inventory" and (type(r["active"]) is not bool or r["enrolled"] > r["minute"]):
                raise ValueError("invalid inventory enrollment")
            key = (r["asset"],r["minute"])
            if r["id"] in seen_ids or key in seen_slots:
                raise ValueError(f"ambiguous duplicate in {feed}: {r['id']}")
            seen_ids.add(r["id"])
            seen_slots.add(key)


def last(rows, cutoff):
    return {r["asset"]:r for r in sorted(rows,key=lambda m:m["minute"]) if r["minute"] <= cutoff}


def summarize(inventory, health, at, grace, heartbeat):
    inv, heart = last(inventory,at), last(health,at)
    reports, categories = {}, defaultdict(Counter)
    for asset in sorted(set(inv) | set(heart)):
        primary, note = inv.get(asset),heart.get(asset)
        category = primary["category"] if primary else "unknown"
        if primary and not primary["active"]:
            verdict, why = "out_of_scope", "Latest inventory marks asset inactive"
        elif not primary:
            verdict, why = "unknown_inventory", "Health reported before any inventory snapshot at cutoff"
        else:
            elapsed = at-note["minute"] if note else None
            installed = note and note["minute"] >= primary["enrolled"]
            if not installed and at-primary["enrolled"] < grace:
                verdict, why = "onboarding_grace", "No post-enrollment health record yet; grace window still active"
            elif not installed:
                verdict, why = "offline", "No post-enrollment health record at cutoff"
            elif elapsed > heartbeat:
                verdict, why = "offline", "Latest recorded heartbeat exceeds allowed age"
            elif note["config"] < primary["required_config"]:
                verdict, why = "stale_config", "Latest reported version is below this inventory snapshot's minimum"
            else:
                verdict, why = "covered", "Fresh post-enrollment heartbeat meets the required version"
        report = {"classification":verdict,"reason":why,
                  "inventory_id":primary["id"] if primary else None,
                  "health_id":note["id"] if note else None, "category":category,
                  "inventory_minute":primary["minute"] if primary else None,
                  "health_minute":note["minute"] if note else None,
                  "heartbeat_age_minutes":at-note["minute"] if note else None,
                  "config_seen":note["config"] if note else None,
                  "config_required":primary["required_config"] if primary else None}
        reports[asset] = report
        categories[category][verdict] += 1
    rollouts = {}
    for category,c in sorted(categories.items()):
        eligible = c["covered"] + c["offline"] + c["stale_config"]
        rollouts[category] = {"eligible":eligible,"covered":c["covered"],
                              "coverage_ratio":c["covered"]/eligible if eligible else None,
                              "counts":dict(sorted(c.items()))}
    return {"cutoff":at,"assets":reports,"rollouts":rollouts}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("inventory",type=Path); p.add_argument("health",type=Path)
    p.add_argument("--at",type=int,required=True)
    p.add_argument("--bucket",type=int,default=15)
    p.add_argument("--buckets",type=int,default=4)
    p.add_argument("--grace",type=int,default=20)
    p.add_argument("--heartbeat",type=int,default=10)
    p.add_argument("--gate",action="store_true",help="exit 1 if latest cutoff has offline, stale or unknown assets")
    a=p.parse_args()
    if a.at<0 or a.grace<0 or a.bucket<1 or a.heartbeat<1 or not 1<=a.buckets<=100:
        p.error("invalid timing settings")
    try:
        inventory,health = (json.loads(f.read_text(encoding="utf-8")) for f in (a.inventory,a.health))
        check(inventory,health)
        ends = range(max(0,a.at//a.bucket-a.buckets+1)*a.bucket,a.at+1,a.bucket)
        trend = []
        for minute in ends:
            sample = summarize(inventory,health,minute,a.grace,a.heartbeat)
            trend.append({"cutoff":minute,"rollouts":sample["rollouts"]})
        current = summarize(inventory,health,a.at,a.grace,a.heartbeat)
        latest = [r["classification"] for r in current["assets"].values()]
        print(json.dumps({"current":current,"trend":trend},indent=2,sort_keys=True))
        blocked = any(s in {"offline","stale_config","unknown_inventory"} for s in latest)
        return 1 if a.gate and blocked else 0
    except (KeyError,TypeError,ValueError,OSError,RecursionError) as exc:
        print(f"Ledger error: {exc}",file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
