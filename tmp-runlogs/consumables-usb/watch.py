"""Read-only USB capture of the game's existing consumable diagnostics."""
import asyncio, json, time
from pathlib import Path
from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.services.house_arrest import HouseArrestService

async def main():
    out = Path('tmp-runlogs/consumables-usb') / time.strftime('%Y%m%d-%H%M%S')
    out.mkdir(parents=True, exist_ok=True)
    print(json.dumps({'capture_directory': str(out.resolve())}), flush=True)
    lockdown = await create_using_usbmux(connection_type='USB')
    previous_generation = previous_state = None
    updates = 0
    started = time.monotonic()
    last_update = started
    async with await HouseArrestService.create(lockdown, 'pro.hariki.ros.95S5DH7355') as afc:
        with (out / 'reports.jsonl').open('w', encoding='utf-8') as log:
            while time.monotonic() - started < 900:
                try:
                    raw = (await afc.get_file_contents('Library/Caches/RyomenX/consumables_diag.txt')).decode('utf-8')
                    report = json.loads(raw[raw.index('{'):])
                    generation = report.get('generated_at')
                    if generation != previous_generation:
                        updates += 1
                        last_update = time.monotonic()
                        previous_generation = generation
                        log.write(json.dumps({'host_at':time.time(),'report':report},ensure_ascii=False)+'\n');log.flush()
                        observation = (report.get('observations') or [{}])[-1].get('state', {})
                        item_defs = (report.get('native_items') or {}).get('items', [])
                        names = {str(row['id']): row.get('name',str(row['id'])) for row in item_defs if 'id' in row}
                        summary = {'hp':observation.get('hp'),'maxHp':observation.get('maxHp'),
                            'boost':observation.get('boost'),'energy':observation.get('energy'),
                            'using':observation.get('curSingItemID'),
                            'items':{names[k]:v for k,v in observation.get('items',{}).items() if k in names},
                            'callback_capture_enabled':(report.get('experiment') or {}).get('enabled',False)}
                        if summary != previous_state or updates == 2:
                            print(json.dumps({'live':updates>=2,'generated_at':generation,'state':summary},ensure_ascii=False),flush=True)
                            previous_state = summary
                        if updates == 1: (out/'baseline.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
                    if time.monotonic()-last_update > 20:
                        print(json.dumps({'warning':'Diagnostic is not updating; open the game and keep its engine active.'}),flush=True)
                        last_update=time.monotonic()
                except Exception as error:
                    print(json.dumps({'error':type(error).__name__,'detail':str(error)[:180]}),flush=True)
                await asyncio.sleep(1)
    print('Capture window ended',flush=True)

asyncio.run(main())
