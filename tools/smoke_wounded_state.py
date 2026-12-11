"""Python; RosPayload; embedded Python runtime; engine build v146: downed-state fallback."""
import ast
from pathlib import Path
from types import SimpleNamespace

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
node = next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == '_pb_wounded')
scope = {}
exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), scope)
is_wounded = scope['_pb_wounded']

assert not is_wounded(SimpleNamespace(isWounded=False, _isWounded=False))
assert is_wounded(SimpleNamespace(isWounded=True, _isWounded=False))
assert is_wounded(SimpleNamespace(isWounded=False, _isWounded=True))
assert is_wounded(SimpleNamespace(isWounded=lambda: False, _isWounded=lambda: True))
assert not is_wounded(SimpleNamespace(isWounded=lambda: 1 / 0, _isWounded=False))
print('downed-state flags: public and replicated fallback pass')
