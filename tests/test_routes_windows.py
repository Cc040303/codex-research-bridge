"""Windows smoke tests with Node.js, PowerShell 7 and MCP. Uses a mock npm CLI only."""
import os, sys, json, subprocess as sp, tempfile
if __name__ != "__main__":
    import unittest
    raise unittest.SkipTest("Run Windows integration tests as a standalone script.")
from pathlib import Path
from types import SimpleNamespace

stub=r"""
const args=process.argv.slice(2),emit=e=>console.log(JSON.stringify(e))
if(args.includes('--version')) console.log('codex-cli MOCK')
else if(args.includes('features')) console.log('code_mode_host stable true')
else if(args.includes('app-server')){
require('readline').createInterface({input:process.stdin}).on('line',line=>{
const {method,id}=JSON.parse(line)
if(id)emit({id,result:method==='account/read'?{account:{type:'chatgpt'}}:method==='model/list'?{data:[{model:'mock',supportedReasoningEfforts:[{reasoningEffort:'low'}]}]}:{}})
})
}else if(args.includes('exec')){
global.promptText='';process.stdin.on('data',chunk=>global.promptText+=chunk)
process.stdin.on('end',()=>{
let k=process.env.CASE
if(k==='proof'){
const fs=require('fs'),text=global.promptText;
const nonce=text.match(/ASCII prefix ([0-9a-f]+)/)[1];
const digest=require('crypto').createHash('sha256').update(nonce).update(fs.readFileSync('brief.txt')).digest('hex');
emit({type:'item.completed',item:{type:'agent_message',text:'OK\nBRIDGE_READ '+digest}})
emit({type:'turn.completed'});return}
if(k==='fatal'){console.error('codex-code-mode-host missing');process.exitCode=1;return}
if(k==='tool')emit({type:'item.completed',item:{type:'command_execution',status:'failed',exit_code:1,aggregated_output:'codex-code-mode-host missing'}})
if(k==='diag')emit({type:'error',message:'codex-code-mode-host unavailable'})
if(k==='turn'){emit({type:'turn.failed',error:{message:'tool unavailable'}});return}
emit({type:'item.completed',item:{type:'agent_message',text:'Cannot read the file.'}})
emit({type:'turn.completed'})
})
}else process.exit(5)
"""
with tempfile.TemporaryDirectory() as temp:
    if os.name != 'nt':
        print('Skipped Windows npm wrapper test')
        sys.exit(0)
    root=Path(temp).resolve()
    npm=root/'node_modules/@openai/codex/bin'
    npm.mkdir(parents=True)
    (npm/'codex.js').write_text(stub)
    wrapper=root/'codex.cmd'
    wrapper.write_text('exit /b 110')
    os.environ['CODEX_BIN']=str(wrapper)
    os.environ.pop('CODEX_BRIDGE_CHILD',None)
    brief=root/'brief.txt'
    brief.write_text('List scripts')
    p=Path(__file__).resolve().parents[1]/'codex-research-bridge/scripts'
    sys.path.insert(0,str(p))
    import server
    server.root=root
    server.args=SimpleNamespace(non_git=True,timeout=15,allow_write=False)
    selection=['--model','mock','--effort','low','--tier','default','--confirmed']
    def run(argv):
        r=sp.run(argv,timeout=18,capture_output=True,stdin=sp.DEVNULL)
        if not r.stdout: raise Exception(r.stderr.decode(errors='ignore')[-500:])
        return json.loads(r.stdout)
    cli=[sys.executable,'-B',p/'bridge.py']
    assert server.codex_check()['ok'] and server.codex_options()['ok']
    for case in ('tool','diag','turn','fatal'):
        os.environ['CASE']=case
        a=run(cli+['exec','--workspace',root,'--prompt','list scripts','--non-git']+selection)
        b=run(['pwsh','-NoProfile','-File',p/'find_and_run_codex.ps1','-Workspace',root,'-BriefFile',brief,'-Model','mock','-ReasoningEffort','low','-ServiceTier','default','-Confirmed','-NonGit','-Sandbox','read-only'])
        c=server.codex_run('list scripts',model='mock',effort='low',tier='default',confirmed=True)
        while c.get('pending'):c=server.codex_status(c['job_id'])
        print(case,[x['ok'] for x in (a,b,c)],a.get('message') or a.get('error'))
        assert all(not x['ok'] and x['status']==('partial' if case in ('tool','diag') else 'failed') for x in (a,b,c))

    os.environ['CASE']='proof'
    a=run(cli+['exec','--workspace',root,'--prompt','Read brief','--input','brief.txt','--non-git']+selection)
    b=run(['pwsh','-NoProfile','-File',p/'find_and_run_codex.ps1','-Workspace',root,'-BriefFile',brief,'-Model','mock','-ReasoningEffort','low','-ServiceTier','default','-Confirmed','-NonGit','-Sandbox','read-only','-InputFile','brief.txt'])
    c=server.codex_run('Read brief',inputs=['brief.txt'],model='mock',effort='low',tier='default',confirmed=True)
    while c.get('pending'):c=server.codex_status(c['job_id'])
    assert all(x['ok'] and x['model_file_access']=='verified' and x['message']=='OK' for x in (a,b,c)),(a,b,c)
    print('Read proof passed through CLI, PowerShell and MCP handler')
