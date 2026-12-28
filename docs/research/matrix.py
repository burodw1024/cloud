"""Isolated eligibility test. Run in a fresh interpreter from the repository root."""
import sys, types, itertools
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from django.conf import settings
settings.configure(SECRET_KEY='synthetic-only',INSTALLED_APPS=['django.contrib.auth','django.contrib.contenttypes','agentic_ai'],DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'}},USE_TZ=True)
import django
django.setup()
from django.db import connection
from django.contrib.auth.models import User,Group
from django.utils import timezone
from agentic_ai.models import AgentTool, UserToolAccess, BusinessModule
sys.modules['chat.dynamic_config']=types.SimpleNamespace(get_setting=lambda k,d='':d,get_llm_model=None)
from agentic_ai.mcp_gateway import _authorized_names
with connection.schema_editor() as editor:
    for model in (Group,User,BusinessModule,AgentTool,UserToolAccess):
        editor.create_model(model)
group=Group.objects.create(name='Audit')
m=BusinessModule.objects.create(name='Test',slug='test')
t=AgentTool.objects.create(name='test-report',module=m,allowed_roles=['Audit'])
grants=errors=total=0
for active,module,tool,member,explicit,selected,expired in itertools.product([False,True],repeat=7):
    u=User.objects.create(username='case'+str(total),is_active=active)
    if member: u.groups.add(group)
    m.is_active=module
    m.save()
    t.is_active=tool
    t.save()
    if explicit:
        policy=UserToolAccess.objects.create(user=u,expires_at=timezone.now()-timezone.timedelta(days=1) if expired else None)
        if selected: policy.tools.add(t)
    expected=active and module and tool and ((selected and not expired) if explicit else member)
    actual=t.name in _authorized_names(u)
    grants+=actual
    errors+=actual!=expected
    total+=1
print(total,'cases',grants,'grants',total-grants,'denials',errors,'mismatches')
assert errors==0
