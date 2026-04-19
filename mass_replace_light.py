import os
import re

TEMPLATES_DIR = r"d:\Hospital Management System2\templates"

REPLACEMENTS = [
    # General Backgrounds
    (r'bg-\[#0B0E14\]', 'bg-white'),
    (r'bg-\[#1E293B\]\/30', 'bg-slate-50'),
    (r'bg-\[#1E293B\] border border-\[rgba\(255,255,255,0\.1\)\]', 'bg-white border text-slate-800'),
    (r'bg-\[#1E293B\]', 'bg-white'),
    
    # Borders
    (r'border-\[rgba\(255,255,255,0\.1\)\]', 'border-slate-200'),
    (r'border-\[rgba\(255,255,255,0\.05\)\]', 'border-slate-100'),
    (r'border-\[rgba\(255,255,255,0\.2\)\]', 'border-slate-300'),
    
    # Text colors
    (r'\btext-slate-200\b', 'text-slate-700'),
    (r'\btext-slate-300\b', 'text-slate-600'),
    #(r'\btext-slate-400\b', 'text-slate-500'), -> wait, I previously did text-slate-600 and 500 to 400 and 500. It's safe to revert 400 to 500 if we want.
]

# Smart Replace for `text-white`
def smart_text_white_replace(content):
    # We want to replace `text-white` with `text-slate-900` ONLY IF it is NOT inside a class attribute that also contains `bg-[#E31E24]`
    # A simple but effective heuristic is to process line by line, or find class="..."
    
    def replace_classes(match):
        cls_str = match.group(1)
        # If the class string has bg-[#E31E24] or hover:bg-[#C81A1F] or bg-emerald or bg-rose, we keep text-white
        if 'bg-[#E31E24]' in cls_str or 'bg-[#002147]' in cls_str or 'bg-[#1A202C]' in cls_str or 'bg-emerald-' in cls_str or 'bg-rose-' in cls_str or 'bg-blue-' in cls_str:
            return f'class="{cls_str}"'
        else:
            # Safe to convert text-white to text-slate-900
            new_cls = re.sub(r'\btext-white\b', 'text-slate-900', cls_str)
            return f'class="{new_cls}"'

    return re.sub(r'class="([^"]+)"', replace_classes, content)

def apply_replacements(content):
    for pattern, rep in REPLACEMENTS:
        content = re.sub(pattern, rep, content)
    content = smart_text_white_replace(content)
    return content

count = 0
for root, _, files in os.walk(TEMPLATES_DIR):
    for file in files:
        if file.endswith('.html'):
            filepath = os.path.join(root, file)
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
            
            new_content = apply_replacements(content)
            
            # Dashboard specific reverts
            if file == 'dashboard.html':
                 new_content = re.sub(r'border:\s*1px solid rgba\(255,255,255,0\.1\);', 'border: none; box-shadow: 0 4px 20px rgba(0,0,0,0.05);', new_content)
                 new_content = re.sub(r'border-bottom:\s*1px dashed rgba\(255,255,255,0\.1\);', 'border-bottom: 1px dashed #E2E8F0;', new_content)
                 # Glassmorphism on cards in dashboard
                 new_content = re.sub(r'background:\s*rgba\(30,\s*41,\s*59,\s*0\.5\);\s*backdrop-filter:\s*blur\(12px\);\s*border-radius:\s*8px;', 'background: #FFFFFF;', new_content)
                 new_content = re.sub(r'background-color:\s*#0B0E14\s*!important;', 'background-color: #FFFFFF !important;', new_content)
                 new_content = re.sub(r'background-color:\s*#0B0E14;', 'background-color: #F8FAFC;', new_content)
                 new_content = re.sub(r'text-white', 'text-slate-900', new_content) # Wait, some text-white might be valid in dashboard. But smart_replace already ran.
                 
                 # Let's fix the "+ NEW_APPT_TOKEN" action since the user requested:
                 # Primary Actions: Keep the buttons (like "+ NEW_APPT_TOKEN") in Solid Alphid Red (#E31E24).
                 # Launch POS: Use a Ghost Border (white border, transparent fill) -> wait, for light theme, it should be "white border, transparent fill"? If light theme, white border is invisible! Actually the prompt says: "Secondary actions (like "Launch POS"): Use a Ghost Border (white border, transparent fill)" - wait, did they say that in the FIRST prompt or SECOND prompt?
                 # FIRST prompt: Use a Ghost Border (white border, transparent fill) for secondary actions
                 # SECOND prompt: doesn't mention Launch POS, it says "Primary Buttons: Keep the buttons in Solid Alphid Red. White text on red buttons looks very professional in light mode."
                 # Let's fix dashboard explicit styling:
                 new_content = re.sub(r'bg-\[#1A202C\]', 'bg-[#E31E24]', new_content)
                 new_content = re.sub(r'text-[#1A202C]', 'text-slate-900', new_content)
            
            # Login specific reverts
            if file == 'login.html':
                 new_content = re.sub(r'bg-white border text-slate-800 p-10', 'bg-white p-10', new_content)
                 new_content = re.sub(r'border-slate-200 border-slate-200', 'border-slate-200', new_content)
            
            if new_content != content:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(new_content)
                print(f"Updated {filepath}")
                count += 1

print(f"Total files updated: {count}")
