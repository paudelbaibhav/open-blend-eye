"""Fire dragon head rebuild (build log step 29), command line. The steps live in the add-on:
addons/obe_dragon_skin/head_details.py (Object > OBE Dragon Skin > Fire Head Details in Blender).

    python models/fire_head.py --blend IN.blend --out OUT.blend [--steps colour,horn,snout,mouth,teeth,crown]
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addons"))

from obe_dragon_skin import head_details  # noqa: E402

if __name__ == "__main__":
    head_details.main()
