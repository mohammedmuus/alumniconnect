"""
Member ID card, drawn as a PNG the size of a bank card at 300 dpi.
It carries the Alumni Connect logo, the school logo, the name, the member ID
and a QR code that opens the member's profile.
"""
from io import BytesIO
from pathlib import Path

import qrcode
from django.conf import settings
from PIL import Image, ImageDraw, ImageFont, ImageOps

from siteconfig.models import SiteSettings

W, H = 1012, 638
MAROON, DEEP, BRASS, INK, MUTED, IVORY = (110, 20, 35), (61, 10, 20), (185, 138, 62), (28, 23, 24), (107, 95, 92), (250, 246, 240)
FONTS = Path(settings.BASE_DIR) / "assets_src" / "fonts"
STATIC_IMG = Path(settings.BASE_DIR) / "static" / "img"


def _font(name, size, weight=None):
    font = ImageFont.truetype(str(FONTS / name), size)
    if weight:
        font.set_variation_by_name(weight)
    return font


def _fit(draw, text, name, start, max_width, weight=None, smallest=26):
    size = start
    while size > smallest:
        font = _font(name, size, weight)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 2
    return _font(name, smallest, weight)


def _paste_logo(card, path_or_file, box, background=None):
    try:
        logo = Image.open(path_or_file).convert("RGBA")
    except (OSError, ValueError):
        return
    x, y, w, h = box
    logo.thumbnail((w, h), Image.LANCZOS)
    if background:
        tile = Image.new("RGBA", (w + 24, h + 24), background)
        mask = Image.new("L", tile.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, tile.size[0] - 1, tile.size[1] - 1), 18, fill=255)
        card.paste(tile, (x - 12, y - 12), mask)
    card.alpha_composite(logo, (x + (w - logo.width) // 2, y + (h - logo.height) // 2))


def _paste_photo(card, profile, box):
    """The member's own photo, cropped to a portrait and framed. Returns False when there is none to use."""
    if not profile.photo:
        return False
    try:
        with profile.photo.open("rb") as handle:
            photo = ImageOps.exif_transpose(Image.open(handle)).convert("RGB")
    except (OSError, ValueError):
        return False
    x, y, w, h = box
    photo = ImageOps.fit(photo, (w, h), Image.LANCZOS, centering=(0.5, 0.3))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle((x - 5, y - 5, x + w + 4, y + h + 4), 26, fill=BRASS)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), 22, fill=255)
    card.paste(photo, (x, y), mask)
    return True


def profile_url(profile):
    return f"{settings.SITE_URL}/portal/members/{profile.user.public_id}/"


def render_card(profile):
    card = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(card)

    # maroon band with the brand
    draw.rectangle((0, 0, W, 168), fill=DEEP)
    draw.rectangle((0, 168, W, 176), fill=BRASS)
    site = SiteSettings.load()
    brand_logo = site.logo.path if site.logo else STATIC_IMG / "logo-email.png"
    _paste_logo(card, brand_logo, (44, 42, 84, 84))
    wordmark = _font("Marcellus.ttf", 50)
    draw.text((146, 52), "Alumni", font=wordmark, fill=(255, 255, 255))
    draw.text((146 + draw.textlength("Alumni", font=wordmark), 52), "Connect", font=wordmark, fill=(233, 201, 143))
    draw.text((148, 112), "MEMBER CARD", font=_font("Bricolage.ttf", 22, "SemiBold"), fill=(243, 231, 207))

    school = profile.id_school
    if school and school.logo:
        _paste_logo(card, school.logo.path, (W - 196, 36, 148, 96), background=(255, 255, 255, 255))

    # details, moved right of the photo when the member uploaded one
    left, text_width = 56, 600
    if _paste_photo(card, profile, (56, 220, 176, 220)):
        left, text_width = 264, 420
    name = str(profile.user)
    draw.text((left, 214), name, font=_fit(draw, name, "Marcellus.ttf", 62, text_width), fill=INK)
    label = _font("Bricolage.ttf", 20, "SemiBold")
    value = _font("Bricolage.ttf", 34, "Bold")
    # One SCHOOL heading, then a line per level: O Level first, A Level below it.
    rows = []
    if profile.olevel_school and profile.olevel_year:
        rows.append(("O Level", f"{profile.olevel_school.name}, class of {profile.olevel_year}"))
    if profile.alevel_school and profile.alevel_year:
        rows.append(("A Level", f"{profile.alevel_school.name}, class of {profile.alevel_year}"))
    two = len(rows) > 1
    top = 300 if two else 318
    draw.text((left, top), "MEMBER ID", font=label, fill=MUTED)
    draw.text((left, top + 26), profile.member_id, font=value, fill=MAROON)
    if rows:
        y = top + (88 if two else 100)
        draw.text((left, y), "SCHOOL", font=label, fill=MUTED)
        level_font = _font("Bricolage.ttf", 24, "Bold")
        y += 28
        for level, line in rows:
            draw.text((left, y + 4), level, font=level_font, fill=MAROON)
            indent = 118
            draw.text((left + indent, y), line, font=_fit(draw, line, "Bricolage.ttf", 28, text_width - indent, "Medium", 18), fill=INK)
            y += 42

    # QR code to the profile
    qr = qrcode.QRCode(border=1, box_size=10, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(profile_url(profile))
    qr.make(fit=True)
    code = qr.make_image(fill_color=DEEP, back_color="white").convert("RGBA").resize((236, 236), Image.NEAREST)
    draw.rounded_rectangle((W - 290, 236, W - 38, 488), 20, outline=(231, 221, 210), width=3, fill=(255, 255, 255))
    card.alpha_composite(code, (W - 282, 244))
    draw.text((W - 164, 502), "Scan to view profile", font=_font("Bricolage.ttf", 18, "Medium"), fill=MUTED, anchor="ma")

    # footer
    draw.rectangle((0, H - 70, W, H), fill=IVORY)
    host = settings.SITE_URL.split("//")[-1]
    draw.text((56, H - 48), host, font=_font("Bricolage.ttf", 20, "Medium"), fill=MUTED)
    draw.text((W - 40, H - 48), f"Member since {member_since(profile)}", font=_font("Bricolage.ttf", 20, "Medium"), fill=MUTED, anchor="ra")

    # rounded corners
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), 36, fill=255)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(card, (0, 0), mask)
    return out


def card_png(profile):
    buffer = BytesIO()
    render_card(profile).save(buffer, "PNG", optimize=True)
    return buffer.getvalue()


def card_pdf(profile):
    """The card at true size (85.6 by 54 mm) on an A4 page, ready to print and cut."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    image = render_card(profile)
    flat = Image.new("RGB", image.size, (255, 255, 255))
    flat.paste(image, mask=image.split()[3])
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setTitle(f"{profile.user} {profile.member_id} ID card")
    width, height = 85.6 * mm, 54 * mm
    x, y = (A4[0] - width) / 2, A4[1] - 40 * mm - height
    pdf.drawImage(ImageReader(flat), x, y, width, height)
    pdf.setStrokeColorRGB(0.85, 0.8, 0.76)
    pdf.setDash(2, 2)
    pdf.roundRect(x - 1, y - 1, width + 2, height + 2, 3 * mm)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def member_since(profile):
    """The year the member finished school: Form 6 if they did it, otherwise Form 4, otherwise the year they joined."""
    return profile.alevel_year or profile.olevel_year or profile.created_at.year
