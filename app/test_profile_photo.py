from io import BytesIO

from django.test import SimpleTestCase
from PIL import Image

from app.profile_photo import crop_profile_photo, load_profile_photo


class ProfilePhotoCropTests(SimpleTestCase):
    def setUp(self):
        image = Image.new("RGB", (400, 200))
        for x in range(image.width):
            red = round(x * 255 / (image.width - 1))
            for y in range(image.height):
                image.putpixel((x, y), (red, 80, 120))
        source = BytesIO()
        image.save(source, format="PNG")
        self.photo = load_profile_photo(source.getvalue())

    def test_crop_can_be_repositioned_to_keep_the_face_in_frame(self):
        left = crop_profile_photo(self.photo, 150, 100, 1)
        right = crop_profile_photo(self.photo, 250, 100, 1)
        with Image.open(BytesIO(left)) as left_crop, Image.open(BytesIO(right)) as right_crop:
            self.assertEqual(left_crop.size, (384, 384))
            self.assertGreater(
                right_crop.getpixel((192, 192))[0],
                left_crop.getpixel((192, 192))[0] + 40,
            )

    def test_crop_box_size_changes_the_selected_area(self):
        full = crop_profile_photo(self.photo, 200, 100, 1, crop_fraction=1)
        smaller = crop_profile_photo(self.photo, 200, 100, 1, crop_fraction=0.5)
        with Image.open(BytesIO(full)) as full_crop, Image.open(BytesIO(smaller)) as small_crop:
            full_pixel = full_crop.getpixel((96, 192))[0]
            small_pixel = small_crop.getpixel((96, 192))[0]
            self.assertGreater(small_pixel, full_pixel + 10)

