"""Write net.json for whole-body pairs from the Acer's short NET lines (models/body_nets_acer.sh).

    bash models/body_nets_acer.sh BRANCH b9        # on the Acer, prints: NET b9 body_front:ds,dists ...
    echo "NET b9 ..." | python models/body_netin.py  # in the cloud, then models/body_eye_pairs.py --score

The sheet, blur, blank and other (storm dragon) rows do not change between builds, so they are kept
once in examples/fire_body/net_fixed.json and only our row travels.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(HERE, "..", "examples", "fire_body")


def main():
    fx = json.load(open(os.path.join(EX, "net_fixed.json")))
    for line in sys.stdin:
        if not line.startswith("NET "):
            continue
        _, n, *parts = line.split()
        d = {}
        for q in parts:
            p, v = q.split(":")
            a, b = map(float, v.split(","))

            def f(t):
                return {"dreamsim": t[0], "dists": t[1]}
            d[p] = {"sheet": f((0, 0)), "blur": f(fx["blur"][p]), "blank": f(fx["blank"][p]),
                    "ours": f((a, b)), "other": f(fx["other"][p])}
        json.dump(d, open(os.path.join(EX, "pairs", n, "net.json"), "w"), indent=1)
        print("wrote", n)


if __name__ == "__main__":
    main()
