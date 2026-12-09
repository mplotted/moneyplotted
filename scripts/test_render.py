"""Quick render test: python scripts/test_render.py <script.json> <outdir> [scene indexes...]"""
import json
import sys

from ytauto import db
from ytauto.production import assemble

if __name__ == "__main__":
    db.init()
    sc = json.load(open(sys.argv[1]))
    if len(sys.argv) > 3:
        idx = [int(x) for x in sys.argv[3:]]
        sc["scenes"] = [sc["scenes"][i] for i in idx]
    r = assemble.produce(sc, sys.argv[2], sc.get("kind", "long"), sc.get("id", "test"))
    print(json.dumps(r, indent=1))
