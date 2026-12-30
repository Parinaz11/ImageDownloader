from pathlib import Path
from PIL import Image, ImageOps

root = Path(__file__).resolve().parent
with Image.open(root / 'icon.png') as source:
    image = ImageOps.contain(source.convert('RGBA'), (256, 256), Image.Resampling.LANCZOS)
    square = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
    square.paste(image, ((256-image.width)//2, (256-image.height)//2))
    square.save(root / 'icon.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
print('Created icon.ico from icon.png')
