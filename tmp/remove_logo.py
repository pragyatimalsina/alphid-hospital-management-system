import os
import re

directory = r"d:\Hospital Management System2\templates\core"
target_files = [f for f in os.listdir(directory) if f.endswith(".html")]

# Pattern to match the "H" logo div
logo_pattern = re.compile(r'<div class="w-8 h-8 bg-\[#1A202C\] flex items-center justify-center">\s*<span class="text-white font-black text-lg italic">H</span>\s*</div>', re.DOTALL)

for filename in target_files:
    filepath = os.path.join(directory, filename)
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    
    new_content = logo_pattern.sub('', content)
    
    if new_content != content:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(new_content)
        print(f"Removed logo from: {filename}")
    else:
        print(f"Skipped (no logo found): {filename}")
