"""Python; RosPayload; embedded Python runtime; engine build v155: model X-Ray lifecycle."""
import ast
from pathlib import Path
from types import SimpleNamespace

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_pb_model_xray')
scope = {'_PB_MODEL_XRAY': {}}
exec(compile(ast.Module(body=[function], type_ignores=[]), str(source), 'exec'), scope)
events = []
component = SimpleNamespace(enablePerspectiveEffect=lambda enabled: events.append(enabled))
avatar = SimpleNamespace(id=7, gameObject=SimpleNamespace(GetComponent=lambda name: component if name == 'PlayerTPAppear' else None))
player = SimpleNamespace(avatarInAoI={7: avatar})
scope['_pb_model_xray'](player, True)
assert events == [True]
scope['_pb_model_xray'](None, False)
assert events == [True, False] and not scope['_PB_MODEL_XRAY']
print('model X-Ray enable and cleanup passed')
