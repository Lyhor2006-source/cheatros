"""Check the real aim target, projection, off-screen bearing and toggle isolation."""
import ast
import runpy
import time
from pathlib import Path

scope = runpy.run_path(str(Path(__file__).with_name('smoke_silent_target.py')))
env, config, player = scope['env'], scope['config'], scope['player']
frame, row, selected, other = scope['frame'], scope['row'], scope['selected'], scope['other']
tree = ast.parse(scope['source'].read_text())
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in
             {'_pb_aim_line_frame', '_pb_aim_line_preview', '_pb_choose_bone'}]
exec(compile(ast.Module(body=functions,type_ignores=[]),str(scope['source']),'exec'),env)
line = env['_pb_aim_line_frame']
config.append(1)  # c[50]: visual toggle
config.append(0)  # c[51]: line display mode
config[0] = 1; config[1] = 0; config[13:15] = [0,0]; config[47] = 1
config[49] = env['_pb_target_session'](player)
project = lambda v: (v.x + 50, 50 - v.y) if v.z >= 0 else None

# Camera fallback points to the real camera target without requiring ESP.
assert frame([]) is None
assert line(player,config,1,project) == (1,other.id,0.51,0.48,1)
config[50] = 0
assert line(player,config,1,project) == (0,0,0,0,0)
assert env['_PB_AIM']['target'] == other.id  # Visual switch changes no targeting.
config[50] = 1

# Selected Silent 360 points behind the camera using a bearing, never a fake head point.
assert frame([row()]) is not None
kind, entity_id, x, y, on_screen = line(player,config,1,project)
assert kind == 2 and entity_id == selected.id and not on_screen and x > 0.5 and y > 1
assert env['_PB_SIL']['entity'] is selected

# An on-screen selected target ends at the actual selected bone projection.
selected.head.z = 100
frame([row()])
assert line(player,config,1,project) == (2,selected.id,0.7,0.48,1)
assert line(player,config,1,lambda v: (150,50)) == (2,selected.id,1.5,0.5,0)
selected.head.z = -100

# Match changes, stale silent snapshots and no-target frames hide or replace the line.
config[49] = 0
assert frame([row()]) is None
assert line(player,config,1,project)[1] == other.id
config[49] = env['_pb_target_session'](player)
frame([row()])
env['_PB_SIL']['ts'] = time.monotonic() - 1
assert line(player,config,1,project) == (0,0,0,0,0)
config[0] = 0
frame([])
assert line(player,config,1,project) == (0,0,0,0,0)
# Retina framebuffer pixels and normalized projections map to the same UI point.
screen_function = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_pb_aim_screen']
exec(compile(ast.Module(body=screen_function,type_ignores=[]),str(scope['source']),'exec'),env)
config[0] = 1; config[16:22] = [300,300,0,0,300,300]
selected.head.z = 100
frame([row()])
assert line(player,config,1,lambda v: (210,144)) == (2,selected.id,0.7,0.48,1)
assert line(player,config,1,lambda v: (0.7,0.48)) == (2,selected.id,0.7,0.48,1)
# Line conditions never change the aim trigger or target. Scoped firing also
# counts as Firing Only, and Firing or Scoped is an OR rather than an AND.
for line_mode in (0,1,2):
    config[51] = line_mode
    for scoped in (False,True):
        for firing in (False,True):
            scope['camera']._gunSightOpened = scoped
            scope['rail']._isFiring = firing
            result = line(player,config,1,lambda v: (0.7,0.48))
            assert bool(result[0]) == (True,firing,firing or scoped)[line_mode]
            assert config[1] == 0 and env['_PB_SIL']['entity'] is selected
config[50] = 0
assert line(player,config,1,project) == (0,0,0,0,0)
print('aim line: actual camera/silent targets, toggle isolation, normalized projection, off-screen bearing, match changes and expiry passed')
print('aim line modes: Always, Firing Only including scoped fire, and Firing or Scoped truth tables passed')

# Always previews an eligible enemy before the aim trigger activates.
config[50:52] = [1,0]; config[0] = 1; config[1] = 3
config[47] = 0; config[13:15] = [0,0]; config[16:22] = [0]*6
scope['camera']._gunSightOpened = False; scope['rail']._isFiring = False
frame([])
rows = [(other,(50,60),(50,40),False,True,other.position,100)]
world_rows = [row(other,100)]
assert not scope['rotations'] and env['_PB_SIL']['t'] is None
assert line(player,config,1,project,rows,world_rows)[0] == 1
assert not scope['rotations'] and env['_PB_SIL']['t'] is None
config[51] = 1
assert line(player,config,1,project,rows,world_rows)[0] == 0
config[51] = 2; scope['camera']._gunSightOpened = True
assert line(player,config,1,project,rows,world_rows)[0] == 1
scope['camera']._gunSightOpened = False
config[51] = 0; config[47] = 1; config[48] = selected.id
selected.head.z = -100
frame([row()])
assert env['_PB_SIL']['t'] is None
assert line(player,config,1,project,rows,[row(),row(other,100)])[0:2] == (2,selected.id)
assert env['_PB_SIL']['t'] is None and not scope['rotations']
print('aim line idle preview: Always before firing, scoped display, selected 360 and no camera/ray side effects passed')
