"""Makes every logo and icon of the app from one picture: docs/brand/felixa-phantom-logo.png (the frog and the name, on a transparent background).  Run:  python3 tools/make_logo_assets.py

* static/logo_side.png      the logo for the dark side menu: transparent background: sits on the green menu and the welcome page
* static/logo_wide.png      the whole picture on white (the public /logo.png)
* static/logo_stacked.png   the square crop on white
* static/report_cover.png   the whole picture, for the cover of the PDF report
* static/felixa_logo.png, icon-192/512 and the maskable icons, apple-touch-icon, favicons and the Mac app icons: the square crop
"""
import base64
import io
import pathlib

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / 'docs' / 'brand' / 'felixa-phantom-logo.png'
S = ROOT / 'static'


def content_box(im, threshold=24):
    """The box that holds the picture (everything that is not transparent)."""
    return im.getchannel('A').point(lambda v: 255 if v > threshold else 0).getbbox()


def around(im, box, aspect, margin):
    """A crop with the given width / height, centred on `box` with `margin` (a share of the longer side) around it; white is added where the crop goes past the picture."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    cw, ch = w * (1 + 2 * margin), h * (1 + 2 * margin)
    if cw / ch < aspect:
        cw = ch * aspect
    else:
        ch = cw / aspect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    crop = im.crop((round(cx - cw / 2), round(cy - ch / 2), round(cx + cw / 2), round(cy + ch / 2)))
    flat = Image.new('RGB', crop.size, (255, 255, 255))                 # white is added where the crop goes past the picture; the picture is laid on white
    flat.paste(crop, mask=crop.getchannel('A'))
    return flat


def main():
    full = Image.open(SRC).convert('RGBA')
    box = content_box(full)
    tight = full.crop(box)                                          # the side menu, welcome and sign-in pages: no background at all
    wide = around(full, box, 3 / 2, 0.06)                           # the public logo and the cover of the PDF report: 3 to 2 on white
    square = around(full, box, 1, 0.07)                             # the icons and the welcome page: a square on white
    side = tight.resize((780, round(780 * tight.height / tight.width)), Image.LANCZOS)
    side.save(S / 'logo_side.png', optimize=True)
    wide.resize((900, 600), Image.LANCZOS).save(S / 'logo_wide.png', optimize=True)
    wide.resize((1200, 800), Image.LANCZOS).save(S / 'report_cover.png', optimize=True)
    square.resize((360, 360), Image.LANCZOS).save(S / 'logo_stacked.png', optimize=True)
    square.resize((1024, 1024), Image.LANCZOS).save(S / 'felixa_logo.png', optimize=True)
    print('side menu logo', side.size)
    for name, px in (('icon-512.png', 512), ('icon-192.png', 192), ('apple-touch-icon.png', 180), ('favicon-48.png', 48), ('favicon-32.png', 32)):
        square.resize((px, px), Image.LANCZOS).save(S / name, optimize=True)
    for px in (512, 192):                                    # maskable: the phone cuts the icon to a circle or a rounded square, so the picture sits inside the middle 72 per cent
        canvas = Image.new('RGB', (px, px), (255, 255, 255))
        inner = int(px * 0.72)
        canvas.paste(square.resize((inner, inner), Image.LANCZOS), ((px - inner) // 2, (px - inner) // 2))
        canvas.save(S / f'icon-maskable-{px}.png', optimize=True)
    square.resize((48, 48), Image.LANCZOS).save(S / 'favicon.ico', sizes=[(16, 16), (32, 32), (48, 48)])
    small = io.BytesIO()
    square.resize((128, 128), Image.LANCZOS).save(small, 'PNG', optimize=True)
    (S / 'favicon.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><image width="128" height="128" href="data:image/png;base64,' + base64.b64encode(small.getvalue()).decode() + '"/></svg>')
    icon = square.resize((1024, 1024), Image.LANCZOS).convert('RGBA')
    for app in ('Felixa.app', 'Stop Felixa.app', 'Felixa Always On.app', 'Felixa on Phone.app'):
        target = ROOT / app / 'Contents' / 'Resources' / 'felixa.icns'
        if target.parent.exists():
            icon.save(target, format='ICNS')
    print('logo assets written')


if __name__ == '__main__':
    main()
