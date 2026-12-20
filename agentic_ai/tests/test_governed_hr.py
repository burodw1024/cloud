import json
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User, Group
from django.test import TestCase
from jsonschema import ValidationError
from mcp.types import Tool, CallToolResult

from agentic_ai import mcp_gateway as gateway
from agentic_ai.models import AgentTool, SemanticDataset, UserToolAccess
from agentic_ai.semantic import catalog
from agentic_ai.semantic_io import process
from agentic_ai.semantic_engine import TOOL, allowed_policies, compile_plan, render, validate_policy


EXAMPLES = Path(__file__).resolve().parents[2] / 'examples' / 'semantics'


class GovernedHRTests(TestCase):
    def setUp(self):
        self.policy = json.loads((EXAMPLES / 'hr-policy-v2.json').read_text())
        self.tool = AgentTool.objects.create(name=TOOL, semantic_policy=self.policy)
        self.user = User.objects.create_user('analyst')
        self.user.groups.add(Group.objects.create(name='HR Analytics'))
        UserToolAccess.objects.create(user=self.user).tools.add(self.tool)
        raw = (EXAMPLES / 'hr-starter.json').read_text()
        _, token = process(raw, self.user.pk)
        process(raw, self.user.pk, token)
        SemanticDataset.objects.update(active=True)
        self.datasets = catalog([TOOL])
        self.plan = dict(metric='employee_count', dimension='gender', order='desc', limit=1)
        self.response = dict(operation='employee_gender_summary', ok=True, data={'result': {
            'truncated': False, 'rows': [dict(GENDER='M', TOTAL_EMPLOYEES=2),
                                         dict(GENDER='F', TOTAL_EMPLOYEES=5, hidden='private')]}})

    def test_policy(self):
        validate_policy(TOOL, self.policy)
        for delta in [dict(max_rows=True), dict(groups=[]), dict(dimensions=['branch']), dict(sql='x')]:
            with self.assertRaises(ValueError):
                validate_policy(TOOL, dict(self.policy, **delta))
        for disabled in [{}, {TOOL: {'': object()}}]:
            names = {TOOL}
            self.assertEqual(allowed_policies(self.user, names, disabled), {})
            self.assertFalse(names)
        self.user.groups.clear()
        self.assertFalse(allowed_policies(self.user, {TOOL}, self.datasets))

    def test_plan(self):
        for delta in [dict(sql='x'), dict(operation='x'), dict(dimension='overall'),
                      dict(limit=101), dict(limit=True), dict(category='male'), dict(metric='salary')]:
            with self.assertRaises((ValidationError, ValueError)):
                compile_plan(self.policy, self.datasets[TOOL], dict(self.plan, **delta), 'female')
        for key, operation in [('overall', 'employee_total'), ('employment_status', 'employee_status_summary')]:
            plan = dict(metric='employee_count', dimension=key)
            self.assertEqual(compile_plan(self.policy, self.datasets[TOOL], plan, key),
                             dict(operation=operation, params={}))

    def test_results(self):
        raw = {'structuredContent': self.response}
        _, report = render(dict(self.plan, category='M'), raw, [], self.policy, 'M')
        self.assertEqual(report['rows'], [{'Gender': 'M', 'Employees': 2}])
        result = self.response['data']['result']
        for change in [dict(truncated=True), dict(rows=[result['rows'][0]] * 2),
                       dict(rows=[dict(GENDER='F', TOTAL_EMPLOYEES=-1)])]:
            with self.assertRaises(ValueError):
                render(self.plan, {'structuredContent': dict(self.response, data={
                    'result': dict(result, **change)})}, [], self.policy, 'staff')

    def test_gateway(self):
        @asynccontextmanager
        async def transport(*args, **kwargs):
            yield None, None, None

        config = dict(model='test', provider='openai', url='https://example.org/mcp', token='', timeout=5, _datasets=self.datasets,
                      _policies=allowed_policies(self.user, {TOOL}, self.datasets))
        session = AsyncMock()
        session.__aenter__.return_value = session
        tool = Tool(name=TOOL, inputSchema={'type': 'object', 'required': ['operation', 'params']})
        session.list_tools.return_value = SimpleNamespace(tools=[tool], nextCursor=None)
        session.call_tool.return_value = CallToolResult(content=[], structuredContent=self.response)
        with (patch('mcp.client.streamable_http.streamablehttp_client', transport),
              patch('mcp.ClientSession', return_value=session),
              patch.object(gateway, '_model_response', new=AsyncMock()) as model):
            call = {'function': {'name': 'mcp_tool_0', 'arguments': json.dumps(self.plan)}}
            model.return_value = {'choices': [{'message': {'tool_calls': [call]}}]}
            run = async_to_sync(gateway._run)
            output = run(config, self.user, 'top gender', {TOOL})
            parameters = model.await_args.args[1]['tools'][0]['function']['parameters']
            self.assertNotIn('operation', parameters['properties'])
            self.assertEqual(output['raw']['structuredContent']['rows'], [{'Gender': 'F', 'Employees': 5}])
            self.assertEqual(output['plan']['params']['semantic_plan'], self.plan)
            SemanticDataset.objects.update(active=False)
            self.assertEqual(run(config, self.user, 'staff', {TOOL})['status'], 'blocked')
            SemanticDataset.objects.update(active=True)
            self.user.groups.clear()
            self.assertEqual(run(config, self.user, 'staff', {TOOL})['status'], 'blocked')
            session.call_tool.assert_awaited_once_with(TOOL, arguments={
                'operation': 'employee_gender_summary', 'params': {}})
