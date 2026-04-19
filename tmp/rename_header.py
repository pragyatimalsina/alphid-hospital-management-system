import os
import re

directory = r"d:\Hospital Management System2\templates\core"
target_files = [f for f in os.listdir(directory) if f.endswith(".html")]

h1_regex = r'<h1 class="text-sm font-black text-\[#1A202C\] tracking-tight uppercase">Operational Console</h1>'
p_regex = r'<p class="text-\[9px\] text-slate-500 font-bold uppercase tracking-widest">.*?</p>'

# Pattern to match the h1 and p within their parent div
# We look for the h1 and the following p, possibly with whitespace in between
full_pattern = re.compile(f"{h1_regex}\\s*{p_regex}", re.DOTALL)

replacement = '<h1 class="text-sm font-black text-[#1A202C] tracking-tight uppercase">Hospital Management System</h1>'

for filename in target_files:
    filepath = os.path.join(directory, filename)
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    
    new_content = full_pattern.sub(replacement, content)
    
    if new_content != content:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(new_content)
        print(f"Modified: {filename}")
    else:
        # Check if only H1 exists (already modified some components)
        if "Operational Console" in content:
             # Fallback: just replace H1 if P is missing or different
             new_content = re.sub(h1_regex, replacement, content)
             if new_content != content:
                 with open(filepath, "w", encoding="utf-8") as f:
                     f.write(new_content)
                 print(f"Modified (H1 only): {filename}")
             else:
                 print(f"Skipped (no match): {filename}")
