import os
import re

TEMPLATES_DIR = r"d:\Hospital Management System2\templates"

REPLACEMENTS = [
    # Global layout background and borders
    (r'bg-slate-50(?!/)', 'bg-[#1E293B]/30'),
    (r'bg-\[#F8FAFC\]', 'bg-[#0B0E14]'),
    (r'\bbg-white\b', 'bg-[#1E293B] border border-[rgba(255,255,255,0.1)]'),
    
    # Borders
    (r'\bborder-slate-200\b', 'border-[rgba(255,255,255,0.1)]'),
    (r'\bborder-slate-100\b', 'border-[rgba(255,255,255,0.05)]'),
    (r'\bborder-slate-50\b', 'border-[rgba(255,255,255,0.05)]'),
    (r'\bborder-slate-300\b', 'border-[rgba(255,255,255,0.2)]'),
    
    # Brand blue to Alphid Red
    (r'\bbg-blue-600\b', 'bg-[#E31E24] shadow-[0_0_15px_rgba(227,30,36,0.3)]'),
    (r'\bbg-blue-500\b', 'bg-[#E31E24]'),
    (r'\bhover:bg-blue-700\b', 'hover:bg-[#C81A1F]'),
    (r'\bhover:bg-blue-600\b', 'hover:bg-[#C81A1F]'),
    (r'\bhover:text-blue-700\b', 'hover:text-[#C81A1F]'),
    (r'\btext-blue-600\b', 'text-[#E31E24]'),
    (r'\btext-blue-500\b', 'text-[#E31E24]'),
    (r'\bbg-indigo-50\b', 'bg-[#E31E24]/10'),
    (r'\bbg-blue-50\b', 'bg-[#E31E24]/10'),
    (r'\btext-indigo-600\b', 'text-[#E31E24]'),
    (r'\btext-indigo-700\b', 'text-[#E31E24]'),
    (r'\bborder-indigo-100\b', 'border-[#E31E24]/30'),
    (r'\bborder-blue-600\b', 'border-[#E31E24]'),
    (r'\bborder-blue-500\b', 'border-[#E31E24]'),
    (r'\bring-blue-500\b', 'ring-[#E31E24]'),
    
    # Text colors to dark mode
    (r'\btext-slate-900\b', 'text-white'),
    (r'\btext-\[#1A202C\]\b', 'text-white'),
    (r'\btext-slate-800\b', 'text-white'),
    (r'\btext-slate-700\b', 'text-slate-200'),
    (r'\btext-slate-600\b', 'text-slate-300'),
    (r'\btext-slate-500\b', 'text-slate-400'),
    (r'\btext-slate-400\b', 'text-slate-500'),
    
    # Corners rounding constraint
    (r'\brounded-md\b', 'rounded-lg'),
    (r'\brounded-sm\b', 'rounded-lg'),
    (r'\brounded-xl\b', 'rounded-lg'),
]

CHART_REPLACEMENTS = [
    (r"'#3B82F6'", "'#E31E24'"),
    (r"'rgba\(59, 130, 246,", "'rgba(227, 30, 36,"),
    (r"stroke:\s*#3B82F6;", "stroke: #E31E24;"),
]

def apply_replacements(content):
    # Only touch text if it's not the sidebar or base which we already manually did, 
    # but the regex is safe enough. Let's run it globally.
    for pattern, rep in REPLACEMENTS:
        content = re.sub(pattern, rep, content)
    for pattern, rep in CHART_REPLACEMENTS:
        content = re.sub(pattern, rep, content)
    return content

count = 0
for root, _, files in os.walk(TEMPLATES_DIR):
    for file in files:
        if file.endswith('.html'):
            filepath = os.path.join(root, file)
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
            
            new_content = apply_replacements(content)
            
            if file == 'dashboard.html':
                 new_content = re.sub(r'border:\s*1px solid #E2E8F0;', 'border: 1px solid rgba(255,255,255,0.1);', new_content)
                 new_content = re.sub(r'border-bottom:\s*1px dashed #E2E8F0;', 'border-bottom: 1px dashed rgba(255,255,255,0.1);', new_content)
                 # Glassmorphism on cards in dashboard
                 new_content = re.sub(r'background:\s*#FFFFFF;', 'background: rgba(30, 41, 59, 0.5); backdrop-filter: blur(12px); border-radius: 8px;', new_content)
                 new_content = re.sub(r'background-color:\s*#FFFFFF\s*!important;', 'background-color: #0B0E14 !important;', new_content)
                 new_content = re.sub(r'background-color:\s*#F8FAFC;', 'background-color: #0B0E14;', new_content)
                 new_content = re.sub(r'\bbg-\[#1A202C\]\b', 'bg-[#E31E24] shadow-[0_0_15px_rgba(227,30,36,0.3)]', new_content) # New appt token primary action
                 # Ghost border for "Launch POS"
                 new_content = re.sub(r'border border-\[#1A202C\] text-\[#1A202C\]', 'border border-white text-white bg-transparent', new_content)

            if new_content != content:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(new_content)
                print(f"Updated {filepath}")
                count += 1

print(f"Total files updated: {count}")
