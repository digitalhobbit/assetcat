"""SVGs rendered with resvg: sizes, colors, contact sheets, embedding input, thumbnails."""

from __future__ import annotations

import io
import json

import pytest

from assetcat import embed as M
from assetcat import raster
from assetcat.cli import main
from assetcat.extract import extract
from assetcat.server import make_thumb

ICONS = "Packs/Icon Store/Vector Icons/icons"


def icon(env, name: str) -> str:
    return str(env["library"] / ICONS / f"{name}.svg")


@pytest.mark.parametrize("attrs, size", [
    ('viewBox="0 0 512 512"', (512, 512)),
    ('width="64" height="32" viewBox="0 0 512 256"', (64, 32)),
    ('width="64px" height="1in"', (64, 96)),
    ('width="10mm" height="10mm"', (96 / 2.54, 96 / 2.54)),
    ('width="100%" height="100%" viewBox="0,0,30,20"', (30, 20)),  # percentages: the viewBox
    ('width="60" viewBox="0 0 30 20"', (60, 40)),  # one side: the viewBox's aspect
    ('', None),  # sized by its content
])
def test_svg_size(tmp_path, attrs, size):
    p = tmp_path / "x.svg"
    p.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" {attrs}/>', encoding="utf-8", newline="\n")
    got = raster.svg_size(str(p))
    assert got == pytest.approx(size) if size else got is None


def test_extract_sizes_and_colors(con):
    rows = {r["path"].rsplit("/", 1)[-1]: r for r in con.execute(f"SELECT * FROM files WHERE path LIKE '{ICONS}/%'")}
    size = {k: (r["width"], r["height"]) for k, r in rows.items()}
    assert size == {"axe.svg": (512, 512), "shield.svg": (64, 32), "flask.svg": (38, 38), "gem.svg": (50, 50)}
    assert all(r["error"] is None for r in rows.values())
    assert rows["axe.svg"]["alpha"] == 2  # anti-aliased: never counted as pixel art


def test_broken_svg(tmp_path):
    p = tmp_path / "broken.svg"
    p.write_text("<svg xmlns=", encoding="utf-8", newline="\n")
    assert "error" in extract(("broken.svg", str(p), "svg", "vector"))[1]
    with pytest.raises(ValueError):
        raster.open_rgba(str(p))


def test_render_fit(env):
    assert raster.render_svg(icon(env, "axe"), 128).size == (128, 128)  # down
    assert raster.render_svg(icon(env, "shield"), 256).size == (64, 32)  # never up unless asked
    assert raster.render_svg(icon(env, "shield"), 256, upscale=True).size == (256, 128)
    assert raster.render_svg(icon(env, "gem"), 100, upscale=True).size == (100, 100)  # content-sized
    im = raster.render_svg(icon(env, "axe"))
    assert im.mode == "RGBA" and im.getpixel((256, 128)) == (255, 255, 255, 255) and im.getpixel((5, 5))[3] == 0


def test_sheet_includes_svgs(capsys):
    main(["sheet", "vector-icons", "--json"])
    assert json.loads(capsys.readouterr().out)["images"] == 4


def test_embed_input_white_on_gray(env):
    im = M.prepare(icon(env, "axe"), 64)
    assert im.size == (64, 64) and im.mode == "RGB"
    assert im.getpixel((32, 16)) == (255, 255, 255) and im.getpixel((2, 2)) == (128, 128, 128)


def test_svg_thumbnail(env):
    from PIL import Image

    with Image.open(io.BytesIO(make_thumb(icon(env, "axe"), 96))) as im:
        assert im.size == (96, 96)
