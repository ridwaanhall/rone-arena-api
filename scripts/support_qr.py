"""Draw the QR code of every wallet in app/core/support.py into public/images/support/.

    uv run --with segno python scripts/support_qr.py
"""

import sys
from pathlib import Path

import segno

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from app.core.support import WALLETS  # noqa: E402

out = ROOT / "public" / "images" / "support"
out.mkdir(parents=True, exist_ok=True)
for wallet in WALLETS:
    # Dark on white with a four-module quiet zone: what phone scanners read best, in either theme.
    qr = segno.make(wallet["address"], error="m")
    size = qr.symbol_size(border=4)[0]
    path = out / f"{wallet['slug']}.svg"
    qr.save(path, kind="svg", scale=1, border=4, dark="#000", light="#fff", xmldecl=False, svgclass=None, lineclass=None)
    # A viewBox, so the code scales to whatever size the page draws it at, crisp at any size.
    svg = path.read_text().replace(f'width="{size}" height="{size}"', f'viewBox="0 0 {size} {size}" shape-rendering="crispEdges"')
    path.write_text(svg)
    print(wallet["slug"])
