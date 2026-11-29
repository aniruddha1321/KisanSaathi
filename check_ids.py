import re

with open(r'C:\Users\HP\Desktop\NS\frontend\templates\index.html', encoding='utf-8') as f:
    html = f.read()

with open(r'C:\Users\HP\Desktop\NS\frontend\static\app.js', encoding='utf-8') as f:
    js = f.read()

html_ids = set(re.findall(r'id=["\']([^"\']+)["\']', html))
js_ids = set(re.findall(r'\$\(["\']([^"\']+)["\']\)', js))

missing = js_ids - html_ids
print("Missing IDs:", missing)

# Also check syntax or duplicate IDs in HTML
all_html_ids = re.findall(r'id=["\']([^"\']+)["\']', html)
duplicates = set([x for x in all_html_ids if all_html_ids.count(x) > 1])
print("Duplicate IDs in HTML:", duplicates)
