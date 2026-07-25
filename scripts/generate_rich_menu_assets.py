"""Generate deterministic, code-native LINE Rich Menu PNG assets."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 2500
HEIGHT = 843
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "static" / "rich_menus"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MENUS = {
    "landlord": (
        ("OVERVIEW", "HOME"),
        ("RENT", "PAYMENTS"),
        ("REPAIR", "MAINTENANCE"),
        ("LEASE", "DOCUMENTS"),
    ),
    "tenant": (
        ("MY LEASE", "HOME"),
        ("REPORT", "PAYMENT"),
        ("REQUEST", "REPAIR"),
        ("TRACK", "STATUS"),
    ),
    "combined": (
        ("ROLES", "OVERVIEW"),
        ("OWNER", "HOME"),
        ("RENT", "PAYMENTS"),
        ("TENANT", "LEASE"),
        ("REPORT", "PAYMENT"),
    ),
}
PALETTE = {
    "landlord": ("#123B5D", "#E8F3F8"),
    "tenant": ("#155B45", "#E8F7F0"),
    "combined": ("#4B326A", "#F2ECF8"),
}


def generate(role, labels):
    dark, light = PALETTE[role]
    image = Image.new("RGB", (WIDTH, HEIGHT), light)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, 74)
    small = ImageFont.truetype(FONT, 38)
    base, remainder = divmod(WIDTH, len(labels))
    x = 0
    for index, (primary, secondary) in enumerate(labels):
        cell_width = base + (1 if index < remainder else 0)
        if index % 2:
            draw.rectangle((x, 0, x + cell_width - 1, HEIGHT - 1), fill="#FFFFFF")
        center = x + cell_width // 2
        icon_top = 170
        draw.rounded_rectangle(
            (center - 70, icon_top, center + 70, icon_top + 140),
            radius=28,
            outline=dark,
            width=12,
        )
        draw.line(
            (center - 38, icon_top + 70, center + 38, icon_top + 70),
            fill=dark,
            width=10,
        )
        for text, y, selected_font in (
            (primary, 390, font),
            (secondary, 500, small),
        ):
            box = draw.textbbox((0, 0), text, font=selected_font)
            draw.text(
                (center - (box[2] - box[0]) // 2, y),
                text,
                font=selected_font,
                fill=dark,
            )
        if index:
            draw.line((x, 80, x, HEIGHT - 80), fill=dark, width=3)
        x += cell_width
    image.save(OUTPUT / f"{role}-v1.png", format="PNG", optimize=True)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for role, labels in MENUS.items():
        generate(role, labels)


if __name__ == "__main__":
    main()
