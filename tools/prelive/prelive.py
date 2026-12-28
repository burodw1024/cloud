"""BURO readiness checks. Run offline as a script or via Django shell in isolated staging."""
import json, os, sys, time, uuid, csv
from pathlib import Path
from types import SimpleNamespace as Obj


def hr_questions():
    from agentic_ai.hr_reports import REPORTS, RANGE
    topics = {
        'employee_total':['How many employees are there?', 'মোট কর্মী কতজন?'],
        'employee_gender_summary':['Employee count by gender','লিঙ্গভিত্তিক কর্মী সংখ্যা কত'],
        'employee_status_summary':['Employee count by employment status','চাকরির অবস্থা অনুযায়ী কর্মী সংখ্যা কত']}
    samples = dict(name='Rahman', employeeid='1001', employeecode='EMP001',
                   designation='Manager', status='Regular', sitecode='101')
    for op, report in REPORTS.items():
        topics[op] = [q.format(**samples) for q in report.questions]
    topics[RANGE].append('Employees joining between 2025-04-01 and 2025-06-30')
    return topics


def financial(branch, zone):
    levels = dict(LOAN='loans', MEMBER='members', BRANCH='branches', ZONE='zones',
                  AREA='areas', DIVISION='divisions', PRODUCT='products', EMPLOYEE='employees')
    savings = {'period-summary':'by product for branch '+branch,
               'branch-summary':'by branch', 'zone-summary':'by zone',
               'zone-branches':'by branch in zone '+zone,
               'branch-product-summary':'by branch and product',
               'zone-product-summary':'by zone and product'}
    for month, n in [('01',3),('02',5)]:
        start = '2025-'+month+'-01'
        end = '2025-0'+str(int(month)+1)+'-01'
        dates = dict(from_date=start,to_date_exclusive=end)
        for level,label in levels.items():
            yield 'Loans', level, f'Top {n} {label} by overdue amount as of {start}', dict(
                level=level,report_date=start,top_n=n,sort_by='DUEAMOUNT',sort_order='DESC')
        for op,label in savings.items():
            extra = dict(branch_code=branch)
            if op=='zone-branches': extra['zone_code']=zone
            if op!='period-summary': label += ' for branch '+branch
            yield 'Savings',op,f'Show savings deposits, withdrawals and net change {label} from {start} to {end} exclusive',dict(operation=op,**dates,**extra)
        yield 'Branch activity','activity',f'Show branch activity for branch {branch} from {start} to {end} exclusive',dict(branch_code=branch,**dates)


def offline():
    import types, sqlite3, contextlib
    sys.path.insert(0,str(Path.cwd()))
    os.environ['HR_REPORT_CATALOG']=str(Path('examples/semantics/hr-catalog.json').resolve())
    from django.conf import settings
    settings.configure(SECRET_KEY=uuid.uuid4().hex, INSTALLED_APPS=['django.contrib.auth','django.contrib.contenttypes','agentic_ai'],
        DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'}},USE_TZ=True)
    import django
    django.setup()
    sys.modules['chat.dynamic_config']=types.SimpleNamespace(get_setting=lambda k,d='':d,get_llm_model=None)
    from django.db import connection
    from django.contrib.auth.models import User, Group
    from agentic_ai.models import AgentTool, UserToolAccess, BusinessModule, LoanAccessPolicy, LoanBranch, LoanZone
    from agentic_ai.mcp_gateway import _authorized_names
    from agentic_ai.hr_reports import REPORTS, CATALOG, RANGE
    from agentic_ai.hr_oracle_adapter import BASE_OPERATIONS, dispatch, input_schema
    from agentic_ai.semantic_engine import compile_plan, render, ROUTES
    from agentic_ai.hr_intent import requested_plan
    from agentic_ai.hr_preset import OPERATIONS
    from agentic_ai.application_scope import ApplicationLoanGrant, validate_response, ORACLE_ACTIVITY_COUNTS, ORACLE_ACTIVITY_TOTALS
    from agentic_ai.savings_presentation import present_savings
    from agentic_ai.business_question_help import is_savings_report_request
    from agentic_ai.native_loan_query import validate_native_call, present_native_query
    from jsonschema import Draft202012Validator
    from unittest.mock import MagicMock
    with connection.schema_editor() as db:
        for cls in (Group,User,BusinessModule,AgentTool,UserToolAccess,LoanZone,LoanBranch,LoanAccessPolicy):
            db.create_model(cls)
    user=User.objects.create_user('qa_virtual',password=None)
    role=Group.objects.create(name='QA')
    user.groups.add(role)
    LoanAccessPolicy.objects.create(user=user,mode='ALL')
    access=UserToolAccess.objects.create(user=user)
    modules={'HR':'oracle-hr-analytics','Loans':'loan-due-report','Savings':'qa-savings','Branch activity':'oracle-branch-activity'}
    for label,name in modules.items():
        module=BusinessModule.objects.create(name=label,slug=label.lower().replace(' ','-'))
        access.tools.add(AgentTool.objects.create(module=module,name=name))
    def check(condition):
        if not condition: raise ValueError('Failed expectation')
    policy=dict(version=2,groups=['QA'],reports={k:['QA'] for k in REPORTS},dimensions=list(ROUTES),max_rows=500)
    allowed=set(REPORTS)|BASE_OPERATIONS
    validator=Draft202012Validator(input_schema(allowed))
    def base(operation,params):
        row={'TOTAL_EMPLOYEES':1}
        if OPERATIONS[operation]: row[OPERATIONS[operation]]='Female' if operation=='employee_gender_summary' else 'Regular'
        return dict(operation=operation,ok=True,data=dict(result=dict(truncated=False,rows=[row])))
    def hr(op,q):
        plan=requested_plan(q)
        check(plan and (plan.get('report') or ROUTES[plan['dimension']])==op)
        cols=REPORTS[op].columns if op in REPORTS else dict(TOTAL_EMPLOYEES='count')
        if OPERATIONS.get(op): cols[OPERATIONS[op]]='dimension'
        ds=MagicMock(response_path='data.result.rows')
        ds.semanticmetric_set.all.return_value=[]
        ds.semanticcolumn_set.all.return_value=[Obj(key=k,kind=v) for k,v in cols.items()]
        ds.semanticparameter_set.all.return_value=[Obj(key=k,source='filter' if op in CATALOG else 'date') for k in plan.get('filters',{})]
        call=compile_plan(policy,{op:ds},plan,q)
        validator.validate(call)
        db=sqlite3.connect(':memory:')
        try:
            if op in REPORTS:
                from agentic_ai.hr_oracle_adapter import SQL
                table=' '.join(SQL[op].split()).split(' FROM ')[1].split()[0]
                values={k:1 if v!='dimension' else 'Sample' for k,v in cols.items()}
                values.update(EMPLOYEE_ID='1001',EMPLOYEEID='1001',EMPLOYEECODE='EMP001',EMPLOYEENAME='Rahman',
                    DESIGNATIONNAME='Manager',EMPSTATUS='Regular',SITECODE='101',MONTH='2025-04',JOINED_ON='2025-04-10')
                db.execute('CREATE TABLE '+table+' AS SELECT '+','.join('? AS '+k for k in values),tuple(values.values()))
            result=dispatch(Obj(cursor=lambda:contextlib.closing(db.cursor())),**call,allowed_operations=allowed,original_handler=base)
            title,output=render(plan,{'structuredContent':result},[],policy,q)
            check(len(output['rows'])==1 and output['rows'][0])
            return title+' — '+json.dumps(output['rows'][0],ensure_ascii=False)
        finally:
            db.close()
    def finance(label,op,q,args):
        branch='0253'
        scope=dict(authorization_mode='APPLICATION_SCOPE',authorized_branch_count=1)
        raw=dict(success=True,scope=scope)
        grant=ApplicationLoanGrant({},[branch],args)
        if label=='Loans':
            validate_native_call(Obj(inputSchema={'type':'object'}),args,q)
            row=dict(RANK_NO=1,BRANCHCODE=branch,ENTITY_CODE=branch if op=='BRANCH' else 'Q1',
                     ENTITY_NAME='Sample',DUEAMOUNT=120,MEMBERID='Q1')
            raw.update(**args,row_count=1,data=[row])
            env={'structuredContent':raw}
            validate_response(env,grant)
            view=present_native_query(env,args)
            check(view['raw']['structuredContent']['rows'][0]['DUEAMOUNT']=='120')
            return 'Sample rank 1 · overdue 120'
        if label=='Savings':
            check(is_savings_report_request(q))
            grant.report_kind='savings'
            scope.update({k:v for k,v in args.items() if k!='operation'})
            raw['data']=[dict(branch_code=branch,total_deposits=100,total_withdrawals=20,net_movement=80)]
            env={'structuredContent':raw}
            validate_response(env,grant)
            view=present_savings(env,op)
            check(view['raw']['structuredContent']['rows'][0]['NET_MOVEMENT']=='80')
            return 'Deposits 100 · withdrawals 20 · net 80'
        grant.report_kind='oracle_activity'
        validate_response({'structuredContent':dict(args,**dict.fromkeys(ORACLE_ACTIVITY_COUNTS,1),
            **dict.fromkeys(ORACLE_ACTIVITY_TOTALS,50))},grant)
        return 'Branch 0253 · deposit 50 · withdrawal 50'
    cases=[('HR',op,q,{}) for op,qs in hr_questions().items() for q in qs[:2]]+list(financial('0253','07'))
    w=csv.writer(sys.stdout)
    w.writerow(['Module','Topic','Question','Synthetic check','Sample output or error'])
    for label,op,q,args in cases:
        try:
            check(modules[label] in _authorized_names(user))
            answer=hr(op,q) if label=='HR' else finance(label,op,q,args)
            w.writerow([label,op,q,'PASS',answer])
        except Exception as e:
            w.writerow([label,op,q,'FAIL',str(e)[:180]])

def topics(record, remote, branch, zone):
    """Union of configured semantic operations and published operation names."""
    from agentic_ai.hr_preset import TOOL
    from agentic_ai.native_loan_query import supports_native_query
    from agentic_ai.business_question_help import is_savings_report_tool
    props=remote.inputSchema.get('properties',{}) if remote else {}
    entries={d.operation:list(d.semanticexample_set.values_list('question',flat=True))
             for d in record.semanticdataset_set.filter(active=True)}
    generic=entries.pop('',[]) + [record.example_question]
    if record.module_id:
        generic.extend(record.module.starter_questions.splitlines())
    for op in props.get('operation',{}).get('enum',[]):
        if isinstance(op,str): entries.setdefault(op,[])
    if record.name==TOOL:
        for op,questions in hr_questions().items():
            entries[op]=questions+entries.get(op,[])
    elif remote and supports_native_query(remote,{record.name}):
        for op in props['level']['enum']:
            entries.setdefault(op,[])
    if record.name=='oracle-branch-activity':
        entries.setdefault('activity',[])
    if not entries:
        entries['']=generic
    for op,examples in entries.items():
        generated=[]
        for label,k,q,args in financial(branch,zone):
            if op!=k: continue
            if (label=='Loans' and 'level' in props or
                label=='Savings' and remote and is_savings_report_tool(remote) or
                label=='Branch activity' and record.name=='oracle-branch-activity'):
                generated.append((q,args))
        candidates=generated+[(q,{}) for q in examples if q]
        if op:
            candidates.extend((q,{}) for q in generic if q and op.replace('_',' ').replace('-',' ') in q.lower())
        qs={}
        for q,args in candidates:
            if q.strip(): qs.setdefault(q.strip(),args)
        if len(qs)==1 and record.name!=TOOL:
            q=next(iter(qs))
            qs['Please '+q]={}
        yield op, list(qs.items())[:2]


def probe(user,record,op,q,args,output=None):
    from unittest.mock import patch
    from mcp import ClientSession
    from agentic_ai import mcp_gateway as gw
    from agentic_ai.hr_preset import TOOL
    from agentic_ai.hr_intent import requested_plan
    from agentic_ai.semantic_engine import ROUTES
    original=ClientSession.call_tool
    discover=gw.discover_tools
    safe=set()
    invoked=[]
    reason=[]
    if record.name==TOOL:
        plan=requested_plan(q)
        if not plan or (plan.get('report') or ROUTES.get(plan.get('dimension')))!=op:
            return 'HR_PLAN_MISMATCH'
        args={'operation':op,'params':plan.get('filters',{})}
    async def inspection(*a,**kw):
        listed=await discover(*a,**kw)
        safe.clear()
        safe.update(t.name for t in listed if readonly(t))
        return [t for t in listed if t.name in safe]
    async def guarded(session,name,arguments=None,**kwargs):
        params=arguments or {}
        if name!=record.name or name not in safe or invoked:
            reason.append('UNEXPECTED_TOOL')
        elif op and not args and params.get('operation')!=op:
            reason.append('OPERATION_MISMATCH')
        elif any(params.get(k,{'sort_by':'DUEAMOUNT','sort_order':'DESC','level':'LOAN'}.get(k))!=v
                 for k,v in args.items()):
            reason.append('FILTER_MISMATCH')
        if reason:
            raise ValueError('Pre-live check stopped before dispatch')
        invoked.append(name)
        return await original(session,name,arguments=arguments,**kwargs)
    with patch.object(gw,'discover_tools',inspection),patch.object(ClientSession,'call_tool',guarded):
        result=gw.run_mcp_query(user=user,query=q,module=record.module.slug if record.module_id else '',
                                session_id=uuid.uuid4().hex)
    if reason: return reason[0]
    if not result.get('ok') or result.get('audit_incomplete'):
        return 'FAILED_'+str(result.get('code','audit_or_gateway'))
    if result.get('cached') or not result.get('tool_executed') or invoked!=[record.name] or result.get('tool')!=record.name:
        return 'NO_FRESH_EXECUTION'
    if not str(result.get('answer') or '').strip() or result.get('kind')=='clarification':
        return 'NO_ANSWER'
    payload=result.get('raw') or {}
    if payload.get('isError'): return 'BACKEND_ERROR'
    body=payload.get('structuredContent',{})
    if isinstance(body,dict):
        if body.get('truncated') or body.get('success') is False or body.get('ok') is False:
            return 'INCOMPLETE'
        if body.get('rows')==[] or body.get('data')==[]: return 'EMPTY_REVIEW'
    if output is not None and os.environ.get('BURO_QA_SHOW')=='synthetic':
        output['answer']=str(result['answer'])[:1500]
        if isinstance(body,dict) and isinstance(body.get('rows'),list):
            output['sample']=json.dumps(body['rows'][:2],ensure_ascii=False,default=str)[:2000]
    return 'RESPONDED'


def readonly(t):
    a=getattr(t,'annotations',None)
    return bool(a and a.readOnlyHint is True and a.destructiveHint is not True)


def staging():
    from django.db import transaction
    from django.contrib.auth.models import User,Group
    from django.utils import timezone
    from datetime import timedelta
    from asgiref.sync import async_to_sync
    from agentic_ai import mcp_gateway as gw
    from agentic_ai.models import AgentTool, BusinessModule, UserToolAccess, LoanAccessPolicy, LoanBranch
    from agentic_ai.share_channels import outbound_tool_names,is_twilio_delivery_tool
    if os.environ.get('BURO_QA')!='isolated-staging':
        raise RuntimeError('Use an isolated staging copy with synthetic records and read-only backend credentials.')
    published={t.name:t for t in async_to_sync(gw.discover_gateway)(gw.load_gateway_config())}
    records=list(AgentTool.objects.select_related('module').order_by('name'))
    excluded=outbound_tool_names()
    def block(t):
        if not t.is_active or t.module_id and not t.module.is_active: return 'DISABLED'
        if t.name in excluded or is_twilio_delivery_tool(t.name) or t.requires_approval: return 'MANUAL_ONLY'
        if t.name not in published: return 'NOT_PUBLISHED'
        if not readonly(published[t.name]): return 'READ_ONLY_UNCONFIRMED'
        return ''
    eligible=[t for t in records if not block(t)]
    groups=set()
    for t in eligible:
        policy=t.semantic_policy or {}
        groups.update(policy.get('groups',[]))
        for names in policy.get('reports',{}).values(): groups.update(names)
    b=LoanBranch.objects.active_hierarchy(require_complete=False).select_related('zone').first()
    branch,zone=(b.code,b.zone.code) if b else ('0253','07')
    outcomes=[]
    def emit(label,tool,topic,question,state,ms=0,**details):
        outcomes.append(state)
        print(json.dumps(dict(module=label,tool=tool,topic=topic,question=question,status=state,ms=ms,**details),ensure_ascii=False),flush=True)
    username='qa_'+uuid.uuid4().hex
    # This is a separate management-shell process in a disposable staging copy.
    with transaction.atomic():
        user=User.objects.create_user(username,password=None)
        user.groups.set(Group.objects.filter(name__in=groups))
        expiry=timezone.now()+timedelta(hours=2)
        UserToolAccess.objects.create(user=user,expires_at=expiry).tools.set(eligible)
        LoanAccessPolicy.objects.create(user=user,mode='ALL',expires_at=expiry)
        for mod in BusinessModule.objects.all():
            if not mod.is_active or not mod.tools.filter(is_active=True).exists():
                emit(mod.name,'','','','NO_ACTIVE_TOOLS' if mod.is_active else 'DISABLED')
        for t in records:
            label=t.module.name if t.module_id else 'General'
            blocked=block(t)
            if blocked:
                emit(label,t.name,'','',blocked)
                continue
            try:
                checks=list(topics(t,published[t.name],branch,zone))
            except Exception as exc:
                emit(label,t.name,'','','CATALOG_'+type(exc).__name__)
                continue
            for op,questions in checks:
                if len(questions)<2: emit(label,t.name,op,'','NEEDS_EXAMPLES')
                for q,args in questions:
                    details={}
                    start=time.monotonic()
                    try:
                        state=probe(user,t,op,q,args,details)
                    except Exception as exc:
                        state='ERROR_'+type(exc).__name__
                    emit(label,t.name,op,q,state,round((time.monotonic()-start)*1000),**details)
        transaction.set_rollback(True)
    if User.objects.filter(username=username).exists(): raise RuntimeError('Rollback failed')
    ok=bool(outcomes) and all(s=='RESPONDED' for s in outcomes)
    print(json.dumps(dict(summary='REVIEW_ANSWERS' if ok else 'INCOMPLETE',temporary_user_removed=True,
                          responded=outcomes.count('RESPONDED'),total_records=len(outcomes))),flush=True)
    if not ok: raise SystemExit(2)


if __name__=='__main__' and 'BURO_QA' not in os.environ:
    offline()
elif os.environ.get('BURO_QA')=='isolated-staging':
    staging()
