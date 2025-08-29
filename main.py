# main.py

import base64
from openai import OpenAI
from PIL import Image

client = OpenAI(api_key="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")

def encode_image(image_path):
    with open(image_path, "rb") as img:
        return base64.b64encode(img.read()).decode()

def analyze_plan(image_path, prompt):
    encoded_image = encode_image(image_path)

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": "You are a takeoff analyst for hardscape construction plans."},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{encoded_image}"
                        }
                    }
                ]
            }
        ],
        max_tokens=2000,
    )

    return response.choices[0].message.content

# Run this to test
if __name__ == "__main__":
    result = analyze_plan("landscape 7-2-25 R5.jpg", "Extract all hardscape areas (turf, concrete, walls) with counts, area, and item names.")
    print(result)
