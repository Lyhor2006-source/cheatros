"""Use an owned public REA stdio session and retain native evidence locally."""
import json
from pathlib import Path
import subprocess
import sys

OUT = Path(__file__).resolve().parent
TARGET = OUT / 'ultra/Payload/client.app/Frameworks/HK.framework/HK'
ADDRESSES = ['0x4000','0x40e0','0x4ac4','0x4e2c','0x4ef0','0x51ac','0x5fd0','0x6704','0x8670','0x93b0','0x952c','0x34f10','0x42b14','0x42b20','0x42b2c']


def main():
    error_log = (OUT / 'rea-local-stderr.log').open('wb')
    process = subprocess.Popen(
        [r'C:\Windows\System32\cmd.exe','/d','/c',r'C:\Users\Lyhor\AppData\Roaming\npm\rea.cmd','--mcp'],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=error_log,
        text=True, encoding='utf-8', cwd=OUT)
    serial = 0

    def rpc(method, params):
        nonlocal serial
        serial += 1
        request = {'jsonrpc':'2.0','id':serial,'method':method,'params':params}
        process.stdin.write(json.dumps(request)+'\n')
        process.stdin.flush()
        while True:
            line = process.stdout.readline()
            if not line:
                raise RuntimeError('Owned REA session closed; see rea-local-stderr.log')
            try:
                response = json.loads(line)
            except ValueError:
                continue
            if response.get('id') == serial:
                if 'error' in response:
                    raise RuntimeError(str(response['error']))
                return response['result']

    def call(name, arguments):
        response = rpc('tools/call', {'name':name,'arguments':arguments})
        if response.get('structuredContent') is not None:
            return response['structuredContent']
        blocks = [b['text'] for b in response.get('content',[]) if b.get('type')=='text']
        if len(blocks)==1:
            try:return json.loads(blocks[0])
            except ValueError:pass
        return response

    try:
        hello = rpc('initialize', {'protocolVersion':'2024-11-05','capabilities':{},'clientInfo':{'name':'v148-static-audit','version':'1'}})
        process.stdin.write(json.dumps({'jsonrpc':'2.0','method':'notifications/initialized'})+'\n')
        process.stdin.flush()
        catalog = rpc('tools/list', {})
        (OUT/'rea-local-tools.json').write_text(json.dumps(catalog,indent=2),encoding='utf-8')
        names = {t['name'] for t in catalog['tools']}
        print('Owned REA session initialized; batch available: '+str('batch_decompile' in names),flush=True)
        opened = call('open_binary', {'path':str(TARGET)})
        (OUT/'rea-local-open.json').write_text(json.dumps(opened,indent=2),encoding='utf-8')
        print('Opened v148 HK; analyzing original bytes',flush=True)
        if 'batch_decompile' in names:
            result=call('batch_decompile', {'addresses':ADDRESSES})
            (OUT/'guard_batch.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
            print('Saved guard_batch.json; keys: '+str(list(result)[:10]),flush=True)
            if not result.get('error'):
                return
            print('Batch unavailable; using retained function views',flush=True)
        for address in ADDRESSES:
            result = call('analyze_function', {'procedure':address})
            limits = result.get('error',{}).get('details',{}).get('reported_limits',{})
            evidence_id = limits.get('evidence_id')
            if evidence_id:
                result = call('inspect_analysis_view',{
                    'source':{'kind':'retained-evidence','evidence_id':evidence_id},
                    'view':{'kind':'native','facet':'pseudocode','offset':0,'limit':100000}})
            (OUT/('guard_'+address+'.json')).write_text(json.dumps(result,indent=2),encoding='utf-8')
            print('Saved '+address,flush=True)
    finally:
        if process.poll() is None:
            try:call('close_binary',{})
            except Exception:pass
            process.stdin.close()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.terminate()
        error_log.close()


if __name__=='__main__':
    main()
