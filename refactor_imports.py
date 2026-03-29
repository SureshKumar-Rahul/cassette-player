import re
from pathlib import Path

def refactor_file(filepath):
    content = Path(filepath).read_text()
    lines = content.split('\n')
    new_lines = []
    imports_to_add = []
    
    inside_func = False
    
    # Simple pass to find and remove indented imports
    for line in lines:
        match = re.match(r'^(\s+)(import .*|from .* import .*)$', line)
        if match:
            imp = match.group(2).strip()
            # Ignore some specific comments or multiline logic if any, but our case is simple
            if imp not in imports_to_add:
                imports_to_add.append(imp)
            # Do not add to new_lines
        else:
            new_lines.append(line)
            
    if not imports_to_add:
        return
        
    # Now put imports_to_add at the top, after the docstring or initial existing imports
    # Let's just put them after the last existing top-level import
    final_lines = []
    last_import_idx = -1
    for i, line in enumerate(new_lines):
        if line.startswith('import ') or line.startswith('from '):
            last_import_idx = i
            
    if last_import_idx == -1:
        # no imports found, just put at the top
        insert_idx = 0
    else:
        insert_idx = last_import_idx + 1
        
    # Handle main.py specific try...except for evaluator
    if filepath == 'main.py':
        # we need to be careful with CassetteEvaluator
        evaluator_import = None
        for imp in imports_to_add:
            if 'CassetteEvaluator' in imp:
                evaluator_import = imp
                
        if evaluator_import:
            imports_to_add.remove(evaluator_import)
            eval_block = [
                "try:",
                f"    {evaluator_import}",
                "except ImportError:",
                "    CassetteEvaluator = None"
            ]
            new_lines = new_lines[:insert_idx] + eval_block + new_lines[insert_idx:]
            # update insert_idx
            insert_idx += len(eval_block)
            
    for imp in reversed(imports_to_add):
        new_lines.insert(insert_idx, imp)
        
    Path(filepath).write_text('\n'.join(new_lines))

for f in ['main.py', 'engine/player.py', 'engine/recoder.py', 'engine/synthesizer.py', 'engine/evaluator.py', 'tests/test_stress.py']:
    print(f"Refactoring {f}")
    refactor_file(f)

