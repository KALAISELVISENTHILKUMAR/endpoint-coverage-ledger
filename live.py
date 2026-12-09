"""Recompute endpoint rollout coverage as local inventory/health records arrive."""
import argparse

from ledger import check, summarize
from stream_io import events


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--grace",type=int,default=20)
    p.add_argument("--heartbeat",type=int,default=10)
    p.add_argument("--limit",type=int,default=1000)
    a=p.parse_args()
    if a.grace<0 or a.heartbeat<1 or not 1<=a.limit<=4000:
        p.error("invalid bounds")
    inventory, health, now = [], [], 0

    def update(message):
        nonlocal inventory, health, now
        kind=message.get("feed")
        if kind in ("inventory","health") and set(message)=={"feed","record"}:
            if len(inventory)+len(health)>=a.limit:
                raise ValueError("feed limit")
            row=message["record"]
            inv,hea=(inventory+[row],health) if kind=="inventory" else (inventory,health+[row])
            check(inv,hea)
            # Source clocks may be out of order. Automatically advance, never rewind.
            cutoff=max(now,row["minute"])
        elif kind=="tick" and set(message)=={"feed","at"} and type(message["at"]) is int and message["at"]>=now:
            inv,hea,cutoff=inventory,health,message["at"]
        else:
            raise ValueError("invalid feed message")
        report=summarize(inv,hea,cutoff,a.grace,a.heartbeat)
        inventory,health,now=inv,hea,cutoff
        return {"feed":kind,"report":report}

    return events(update)


if __name__=="__main__":
    raise SystemExit(main())
