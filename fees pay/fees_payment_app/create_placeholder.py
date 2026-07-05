from PIL import Image, ImageDraw, ImageFont
import os

# Create images directory if not exists
os.makedirs('static/images', exist_ok=True)

# Create a simple placeholder image
img = Image.new('RGB', (300, 300), color='#f0f0f0')
draw = ImageDraw.Draw(img)

# Draw a circle
draw.ellipse([50, 50, 250, 250], fill='#d0d0d0')

# Add text
try:
    font = ImageFont.truetype("arial.ttf", 20)
except:
    font = ImageFont.load_default()

text = "QR Not Available"
bbox = draw.textbbox((0, 0), text, font=font)
text_width = bbox[2] - bbox[0]
text_height = bbox[3] - bbox[1]
draw.text(((300 - text_width) / 2, (300 - text_height) / 2), text, fill='#666666', font=font)

# Save the placeholder
img.save('static/images/placeholder.png')
print("Placeholder image created successfully!")
