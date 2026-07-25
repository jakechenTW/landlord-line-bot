"""Generate deterministic, code-native LINE Rich Menu PNG assets."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 2500
HEIGHT = 843
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "static" / "rich_menus"
FONT_PATH = ROOT / "assets" / "fonts" / "RentBotMenuSans-Bold-subset.ttf"
LICENSE_PATH = ROOT / "assets" / "fonts" / "OFL-NotoSansTC.txt"
ASSET_LABELS = {
    "landlord": ("總覽", "收租", "報修", "租約"),
    "tenant": ("我的租約", "回報付款", "我要報修", "進度"),
    "combined": (
        "角色總覽",
        "房東總覽",
        "收租",
        "我的租約",
        "回報付款",
    ),
}
PALETTE = {
    "landlord": ("#123B5D", "#E8F3F8"),
    "tenant": ("#155B45", "#E8F7F0"),
    "combined": ("#4B326A", "#F2ECF8"),
}


def generate(*, role, labels, output_dir):
    dark, light = PALETTE[role]
    image = Image.new("RGB", (WIDTH, HEIGHT), light)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(FONT_PATH), 74)
    base, remainder = divmod(WIDTH, len(labels))
    x = 0
    for index, label in enumerate(labels):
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
        box = draw.textbbox((0, 0), label, font=font)
        draw.text(
            (center - (box[2] - box[0]) // 2, 430),
            label,
            font=font,
            fill=dark,
        )
        if index:
            draw.line((x, 80, x, HEIGHT - 80), fill=dark, width=3)
        x += cell_width
    image.save(output_dir / f"{role}-v1.png", format="PNG", optimize=True)


def generate_all(*, output_dir=OUTPUT):
    output_dir.mkdir(parents=True, exist_ok=True)
    for role, labels in ASSET_LABELS.items():
        generate(role=role, labels=labels, output_dir=output_dir)


def main():
    generate_all()


if __name__ == "__main__":
    main()
