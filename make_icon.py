"""NOVA'nın amber şerit simgesini ICO ve PNG olarak üretir."""
import os

from PIL import Image, ImageDraw

os.makedirs("assets", exist_ok=True)
SIZE = 256
image = Image.new("RGBA", (SIZE, SIZE))
mask = Image.new("L", image.size)
ribbon = ImageDraw.Draw(mask)
points = [(46, 200), (101, 66), (147, 184), (210, 50)]
width = 45
ribbon.line(points, fill=255, width=width, joint="curve")
radius = width // 2
for x, y in points:
    ribbon.ellipse((x - radius, y - radius, x + radius, y + radius), fill=255)

paint = ImageDraw.Draw(image)
for y in range(SIZE):
    t = y / (SIZE - 1)
    color = (255 - round(24 * t), 190 - round(65 * t), 67 - round(44 * t), 255)
    paint.line((0, y, SIZE, y), fill=color)
image.putalpha(mask)
image.save("assets/nova.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
image.save("assets/nova.png")
print("ok")
