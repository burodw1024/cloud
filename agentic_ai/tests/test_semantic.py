import json
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager
from types import SimpleNamespace

from asgiref.sync import async_to_sync
from django.test import TestCase
from mcp.types import CallToolResult, Tool

from agentic_ai import mcp_gateway
from agentic_ai.models import AgentTool, SemanticDataset
from agentic_ai.semantic import catalog, configure_oracle, describe, present


class SemanticTests(TestCase):
    def setUp(self):
        self.tool = AgentTool.objects.create(name='oracle-branch-activity')
        draft = SemanticDataset.objects.create(tool=self.tool, title='Activity', grain='Branch period')
        configure_oracle(draft)
        configure_oracle(draft)
        self.assertEqual(catalog([self.tool.name]), {})
        draft.active = True
        draft.save()
        self.datasets = catalog([self.tool.name])
        self.dataset = self.datasets[self.tool.name]
        self.args = dict(branch_code='0253', from_date='2026-11-01', to_date_exclusive='2026-12-01')
        self.data = dict(self.args, deposit_total=100.1, withdrawal_total=20.1, loan_row_count=0,
                         loanpaid_total=None, intpaid_total=None, saving_row_count=2, invalid_amount_count=0)

    def test_catalog(self):
        self.assertFalse(catalog(['unrelated']))
        self.assertIn('নিট সঞ্চয়', describe(self.dataset))
        self.tool.is_active = False
        self.tool.save()
        self.assertFalse(catalog([self.tool.name]))

    def test_bilingual(self):
        answer, report = present(self.dataset, 'নিট সঞ্চয় কত?', {}, [json.dumps(self.data)])
        self.assertEqual(answer, 'নিট সঞ্চয় — 80.00')
        self.assertEqual(report['rows'][0]['শাখা'], '0253')
        self.assertEqual(len(report['columns']), 13)

    def test_missing_and_invalid(self):
        for changes in [dict(deposit_total=0), dict(deposit_total=None), dict(invalid_amount_count=1)]:
            _, report = present(self.dataset, '', {'structuredContent': {**self.data, **changes}}, [])
            self.assertEqual(report['rows'][0]['Withdrawal percentage'], 'Unavailable')
        with self.assertRaises(ValueError):
            present(self.dataset, '', {'structuredContent': self.args}, [])

    def test_gateway(self):
        @asynccontextmanager
        async def transport(*args, **kwargs):
            yield None, None, None

        from django.contrib.auth.models import User
        from agentic_ai.models import LoanZone, LoanBranch, LoanAccessPolicy, UserToolAccess
        user = User.objects.create_user('analyst')
        zone = LoanZone.objects.create(code='07', name='Zone')
        branch = LoanBranch.objects.create(code='0253', name='Branch', zone=zone)
        LoanAccessPolicy.objects.create(user=user, mode='SELECTED').branches.add(branch)
        self.tool.loan_access_mode = 'UI'
        self.tool.save()
        UserToolAccess.objects.create(user=user).tools.add(self.tool)
        tool = Tool(name=self.tool.name, inputSchema={'type': 'object', 'additionalProperties': False,
                    'required': list(self.args), 'properties': {
            key: {'type': 'string'} for key in self.args}})
        session = AsyncMock()
        session.__aenter__.return_value = session
        session.list_tools.return_value = SimpleNamespace(tools=[tool], nextCursor=None)
        session.call_tool.return_value = CallToolResult(content=[], structuredContent=self.data)
        config = dict(url='https://example.org/mcp', token='', timeout=5, _datasets=self.datasets)
        with (patch('mcp.client.streamable_http.streamablehttp_client', transport),
              patch('mcp.ClientSession', return_value=session),
              patch.object(mcp_gateway, '_select_tool', new=AsyncMock(return_value=({}, (tool.name, self.args))))):
            result = async_to_sync(mcp_gateway._run)(config, user, 'net deposits', {tool.name})
            session.call_tool.assert_awaited_once_with(tool.name, arguments=self.args)
            session.call_tool.return_value = CallToolResult(
                content=[], structuredContent={**self.data, 'branch_code': '9999'})
            with self.assertRaises(mcp_gateway.GatewayError) as caught:
                async_to_sync(mcp_gateway._run)(config, user, 'net deposits', {tool.name})
            self.assertEqual(caught.exception.code, 'loan_scope_unverified')
        self.assertEqual(result['answer'], 'Net savings — 80.00')
        self.assertEqual(list(result['raw']), ['structuredContent'])


class DatasetAdminTests(TestCase):
    def test_dashboard_access(self):
        from django.contrib.auth.models import User, Permission
        from django.test import RequestFactory
        from django.urls import reverse
        from agentic_ai.templatetags.workspace_nav import admin_navigation

        url = reverse('admin:agentic_ai_semanticdataset_changelist')
        request = RequestFactory().get('/')
        staff = User.objects.create_user('reviewer', is_staff=True)
        self.client.force_login(staff)
        request.user = staff
        self.assertFalse(admin_navigation({'request': request}))
        self.assertEqual(self.client.get(url).status_code, 403)
        staff.user_permissions.add(Permission.objects.get(codename='view_semanticdataset'))
        request.user = User.objects.get(pk=staff.pk)
        self.assertIn(url, [link['url'] for link in admin_navigation({'request': request})])
        self.assertContains(self.client.get(reverse('admin:index')), url)
        self.assertContains(self.client.get(url), 'BI semantic layer')
        self.assertEqual(self.client.get(reverse('admin:agentic_ai_semanticdataset_add')).status_code, 403)

    def test_superuser_preset(self):
        from django.contrib.auth.models import User
        from django.urls import reverse

        self.client.force_login(User.objects.create_superuser('owner', password=None))
        tool = AgentTool.objects.create(name='oracle-branch-activity')
        draft = SemanticDataset.objects.create(tool=tool, title='Activity', grain='One branch per period')
        url = reverse('admin:agentic_ai_semanticdataset_changelist')
        self.assertContains(self.client.get(url), 'Open the workspace')
        self.client.post(url, {'action': 'oracle_preset', '_selected_action': [draft.pk]})
        self.assertEqual(draft.semanticmetric_set.count(), 3)
        edit = reverse('admin:agentic_ai_semanticdataset_change', args=[draft.pk])
        self.assertContains(self.client.get(edit), 'নিট সঞ্চয়')
