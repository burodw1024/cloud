from pathlib import Path
import sys,types
sys.path.insert(0,str(Path.cwd()))
from django.conf import settings
settings.configure(SECRET_KEY='sample',ROOT_URLCONF='run',INSTALLED_APPS=['django.contrib.auth','django.contrib.contenttypes','django.contrib.sessions','agentic_ai'],DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'}},TEMPLATES=[dict(BACKEND='django.template.backends.django.DjangoTemplates',APP_DIRS=True)],MIDDLEWARE=['django.contrib.sessions.middleware.SessionMiddleware','django.contrib.auth.middleware.AuthenticationMiddleware'])
import django
django.setup()
sys.modules['chat.dynamic_config']=types.SimpleNamespace(get_setting=lambda k,d='':d,get_llm_model=None)
sys.modules['run']=sys.modules['__main__']
from django.urls import path,include
from agentic_ai.policy_board import policy_board
urlpatterns=[path('',include(([path('board/',policy_board,name='policy_board'),path('access/',policy_board,name='data_access')],'agentic_ai')))]
from django.test.runner import DiscoverRunner
sys.exit(DiscoverRunner().run_tests(['agentic_ai.tests.test_policy_board']))
