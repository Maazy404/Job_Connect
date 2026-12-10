from io import BytesIO

from PIL import Image, ImageOps


def load_profile_photo(image_bytes):
    with Image.open(BytesIO(image_bytes)) as original:
        image = ImageOps.exif_transpose(original)
        if "A" in image.getbands():
            rgba = image.convert("RGBA")
            background = Image.new("RGB", rgba.size, "white")
            background.paste(rgba, mask=rgba.getchannel("A"))
            return background
        return image.convert("RGB")


def crop_profile_photo(image, center_x, center_y, zoom, crop_fraction=1, output_size=384):
    if not 1 <= zoom <= 3:
        raise ValueError("Photo zoom must be between 1x and 3x.")
    if not 0.5 <= crop_fraction <= 1:
        raise ValueError("Crop size must be between 50% and 100%.")
    width, height = image.size
    side = min(width, height) * crop_fraction / zoom
    left = min(max(float(center_x) - side / 2, 0), width - side)
    top = min(max(float(center_y) - side / 2, 0), height - side)
    cropped = image.crop((left, top, left + side, top + side))
    cropped = cropped.resize((output_size, output_size), Image.Resampling.LANCZOS)
    output = BytesIO()
    cropped.save(output, format="JPEG", quality=90, optimize=True)
    return output.getvalue()
