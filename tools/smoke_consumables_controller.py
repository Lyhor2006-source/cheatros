"""Compile actual payload helpers and verify native consumption observation mechanics.

Optional --python2 runs the same production source and portable fixtures on a
Python2.7 interpreter, without importing the game or touching a device.
"""
import argparse
import ast
from pathlib import Path
import subprocess
import unittest

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--python2',type=Path)
parser.add_argument('--output-dir',type=Path)
args=parser.parse_args()
root=Path(__file__).resolve().parents[1]
payload=root/'payload/RosPayload.py'
source=payload.read_text(encoding='utf-8')
tree=ast.parse(source)

def extract(full=False):
    result=[]
    for node in tree.body:
        if isinstance(node,ast.FunctionDef) and node.name.startswith('_pb_uc_'):
            catalog=node.name.startswith('_pb_uc_cat') or node.name=='_pb_uc_item'
            if full or not catalog:result.append(ast.get_source_segment(source,node))
        elif isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and
                target.id in (('_PB_UC_TEST','_PB_UC_NATIVE_TYPES','_PB_UC_NATIVE_VERSION')
                              if full else ('_PB_UC_TEST',)) for target in node.targets):
            result.append(ast.get_source_segment(source,node))
    return '# -*- coding: utf-8 -*-\n'+'\n\n'.join(result)+'\n'

controller,full=extract(),extract(True)
cases=(root/'tools/consumables_controller_cases.py').read_text(encoding='utf-8-sig')
env={'_CONTROLLER_SOURCE':controller,'_FULL_HELPER_SOURCE':full,'__name__':'portable_controller_cases'}
exec(compile(cases,'consumables_controller_cases.py','exec'),env)
suite=unittest.defaultTestLoader.loadTestsFromTestCase(env['ControllerTests'])
result=unittest.TextTestRunner(verbosity=2).run(suite)
if not result.wasSuccessful():raise SystemExit(1)
if args.python2:
    if not args.output_dir:parser.error('--output-dir is required with --python2')
    out=args.output_dir.resolve();out.mkdir(parents=True,exist_ok=True)
    script=out/'production_controller_python2_checks.py'
    text='# -*- coding: utf-8 -*-\n_CONTROLLER_SOURCE = '+repr(controller)+'\n_FULL_HELPER_SOURCE = '+repr(full)+'\n'
    # Future import must stay first in the fixture after its module docstring.
    text+=cases.replace('from __future__ import print_function\n','')
    text+='\nif __name__ == "__main__":\n    unittest.main(verbosity=2)\n'
    script.write_text(text,encoding='utf-8')
    subprocess.run([str(args.python2.resolve()),str(script)],check=True)
