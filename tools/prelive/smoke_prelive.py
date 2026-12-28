"""Exercise the staging runner with an in-memory database and simulated MCP transport."""
import contextlib,io,os,sys,types,json
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch
sys.path.insert(0,str(Path.cwd()))
os.environ['HR_REPORT_CATALOG']=str(Path('examples/semantics/hr-catalog.json').resolve())
os.environ.pop('BURO_QA',None)
import prelive as qa
from django.conf import settings
settings.configure(SECRET_KEY='offline-only',INSTALLED_APPS=['django.contrib.auth','django.contrib.contenttypes','agentic_ai'],
                   DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'}},USE_TZ=True)
import django
django.setup()
sys.modules['chat.dynamic_config']=Obj(get_setting=lambda k,d='':d,get_llm_model=None)
from django.core.management import call_command
call_command('migrate',run_syncdb=True,verbosity=0)
from agentic_ai.models import AgentTool,BusinessModule,LoanZone,LoanBranch
from django.contrib.auth.models import User
from agentic_ai import mcp_gateway as gw
from agentic_ai.hr_intent import requested_plan
from agentic_ai.semantic_engine import ROUTES
from asgiref.sync import async_to_sync
from mcp import ClientSession
LoanBranch.objects.create(code='0253',zone=LoanZone.objects.create(code='07'))
remote=[]
def register(name,props,required=()):
    m=BusinessModule.objects.create(name=name,slug=name)
    AgentTool.objects.create(name=name,module=m)
    remote.append(Obj(name=name,description=name,inputSchema=dict(type='object',properties=props,required=list(required)),
                      annotations=Obj(readOnlyHint=True,destructiveHint=False)))
register('oracle-hr-analytics',{})
register('oracle-branch-activity',{})
finance=list(qa.financial('0253','07'))
register('qa-savings',{**{k:{'type':'string'} for k in ['from_date','to_date_exclusive']},
             'operation':dict(type='string',enum=sorted({o for label,o,q,a in finance if label=='Savings'}))})
register('loan-due-report',dict(report_date=dict(type='string'),branch_code=dict(type='string'),zone_code=dict(type='string'),
             top_n=dict(type='integer'),sort_by=dict(enum=['DUEAMOUNT']),level=dict(enum=sorted({o for label,o,q,a in finance if label=='Loans'}))),['report_date'])
async def discover(*args,**kwargs):return remote
calls=[]
async def send(session,name,arguments=None,**kw):calls.append(name)
def simulate(user,query,module,**kw):
    assert module in gw._authorized_names(user) and not user.has_usable_password()
    if module=='oracle-hr-analytics':
        p=requested_plan(query)
        args=dict(operation=p.get('report') or ROUTES[p['dimension']],params=p.get('filters',{}))
    else:
        args=next(a for l,k,q,a in finance if q==query)
    async def run():
        await gw.discover_tools(None)
        await ClientSession.call_tool(None,module,arguments=args)
    async_to_sync(run)()
    return dict(ok=True,answer='simulated',tool=module,tool_executed=True)
os.environ['BURO_QA']='isolated-staging'
with patch.object(gw,'discover_gateway',discover),patch.object(gw,'load_gateway_config',dict),patch.object(gw,'discover_tools',discover),patch.object(gw,'run_mcp_query',simulate),patch.object(ClientSession,'call_tool',send):
    out=io.StringIO()
    with contextlib.redirect_stdout(out):qa.staging()
    assert len(calls)==108 and not User.objects.exists()
    remote[0].annotations.readOnlyHint=False
    with contextlib.redirect_stdout(out):
        try:qa.staging()
        except SystemExit as e:assert e.code==2
        else:raise AssertionError('Unsafe tool missed')
    assert len(calls)==138 and not User.objects.exists()
    assert 'READ_ONLY_UNCONFIRMED' in out.getvalue()
print('Simulated transport: 108 calls, unsafe tool blocked on second run, both user rollbacks verified.')
