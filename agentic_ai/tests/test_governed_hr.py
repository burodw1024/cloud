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
            self.assertEqual(compile_plan(self.policy, self.datasets[TOOL], plan, 'total employees' if key == 'overall' else 'count employees by employment status'),
                             dict(operation=operation, params={}))

    def test_published_questions(self):
        from agentic_ai.hr_intent import requested_plan
        for doc in json.loads((EXAMPLES / 'hr-starter.json').read_text())['datasets']:
            for question in doc['examples']:
                with self.subTest(question=question):
                    plan = requested_plan(question)
                    args = compile_plan(self.policy, self.datasets[TOOL], plan, question)
                    self.assertEqual(args, dict(operation=doc['operation'], params={}))

    def test_question_constraints(self):
        from agentic_ai.hr_intent import requested_plan
        self.assertEqual(requested_plan('Show the top 2 employment statuses by employee count'),
                         dict(metric='employee_count', dimension='employment_status', order='desc', limit=2))
        self.assertEqual(requested_plan('Count employees by gender for FEMALE')['category'], 'female')
        self.assertEqual(requested_plan('Show employee counts by gender in descending order')['order'], 'desc')
        for question in ['top 2 genders by employee count', 'count employees by gender',
                         'top 1 gender by employee count in Dhaka', 'active employees by gender',
                         'শাখাভিত্তিক কর্মী সংখ্যা কত?', 'salary by gender', 'count employees by gender last year']:
            with self.subTest(question=question), self.assertRaises(ValueError):
                compile_plan(self.policy, self.datasets[TOOL], self.plan, question)

    def test_envelope(self):
        import copy
        for level in (0, 1, 2):
            for key, value in [('success', False), ('error', 'failed'), ('truncated', True), ('ok', False)]:
                envelope = copy.deepcopy(self.response)
                data = envelope
                for part in ['data', 'result'][:level]:
                    data = data[part]
                data[key] = value
                with self.subTest(level=level, key=key), self.assertRaises(ValueError):
                    render(self.plan, {'structuredContent': envelope}, [], self.policy, 'staff')

    def test_results(self):
        raw = {'structuredContent': self.response}
        _, report = render(dict(self.plan, category='M'), raw, [], self.policy, 'M')
        self.assertEqual(report['rows'], [{'Gender': 'M', 'Employees': 2}])
        result = self.response['data']['result']
        for change in [dict(truncated=True), dict(rows=[]),
                       dict(rows=[dict(GENDER='=foo', TOTAL_EMPLOYEES=10)]), dict(rows=[result['rows'][0]] * 2),
                       dict(rows=[dict(GENDER='F', TOTAL_EMPLOYEES=-1)])]:
            with self.assertRaises(ValueError):
                render(self.plan, {'structuredContent': dict(self.response, data={
                    'result': dict(result, **change)})}, [], self.policy, 'staff')

    def test_policy_removal_requires_disabled_tool(self):
        from django.core.exceptions import ValidationError as InvalidPolicy
        self.tool.semantic_policy = None
        with self.assertRaises(InvalidPolicy):
            self.tool.clean()
        self.tool.is_active = False
        self.tool.clean()

    def test_no_replay_or_snapshot(self):
        from agentic_ai.api import _can_replay_result, record_report_result
        legacy = dict(tool=TOOL, plan={'intent': 'mcp_tool_call'})
        self.assertFalse(_can_replay_result(self.user, legacy))
        result = dict(tool=TOOL, plan={'intent': 'mcp_tool_call', 'params': {'version': 2}})
        with patch('agentic_ai.bangla_summary.remember_report') as save:
            self.assertIs(record_report_result(self.user, 'count', result), result)
            save.assert_not_called()
        AgentTool.objects.filter(pk=self.tool.pk).update(semantic_policy=None)
        self.assertFalse(_can_replay_result(self.user, result))

    def test_idempotency_never_replays_governed_rows(self):
        self.client.force_login(self.user)
        result = dict(ok=True, tool=TOOL, plan={'intent': 'mcp_tool_call', 'params': {'version': 2}},
                      raw={'structuredContent': {'rows': [{'Employees': 12345}]}}, answer='Employees')
        def send():
            return self.client.post('/agentic/api/query/', data=json.dumps({'message': 'total employees'}),
                                    content_type='application/json', HTTP_IDEMPOTENCY_KEY='hr-v2-check')
        with (patch('agentic_ai.api.execute_query', return_value=result) as execute,
              patch('agentic_ai.whatsapp.remember_result') as share):
            self.assertEqual(send().status_code, 200)
            second = send()
            self.assertEqual(second.status_code, 409)
            self.assertNotIn(b'12345', second.content)
            execute.assert_called_once()
            share.assert_not_called()

    def test_direct_selection_with_financial_tools(self):
        tools = [Tool(name=name, inputSchema={'type': 'object'})
                 for name in ['loan-due-report', 'savings-report', TOOL]]
        config = {'_policies': {TOOL: self.policy}}
        select = async_to_sync(gateway._select_tool)
        with patch.object(gateway, '_select_tool_once', new=AsyncMock()) as fallback:
            for doc in json.loads((EXAMPLES / 'hr-starter.json').read_text())['datasets']:
                for question in doc['examples']:
                    message, (name, plan) = select(config, question, tools)
                    self.assertEqual(message['selection_mode'], 'governed_hr')
                    self.assertEqual(name, TOOL)
                    args = compile_plan(self.policy, self.datasets[TOOL], plan, question)
                    self.assertEqual(args, dict(operation=doc['operation'], params={}))
            with self.assertRaises(gateway.GatewayError) as caught:
                select(config, 'total employees', tools[:2])
            self.assertEqual(caught.exception.code, 'hr_unavailable')
            fallback.assert_not_awaited()
            fallback.return_value = ({}, None)
            select({}, 'total employees', tools)
            select(config, 'loan report', tools)
            self.assertEqual(fallback.await_count, 2)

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
            with self.assertRaises(gateway.GatewayError):
                run(config, self.user, 'top 1 gender by employee count in Dhaka', {TOOL})
            session.call_tool.assert_not_awaited()
            parameters = model.await_args.args[1]['tools'][0]['function']['parameters']
            self.assertNotIn('operation', parameters['properties'])
            model.reset_mock()
            finance = [Tool(name=n, inputSchema={'type': 'object'})
                       for n in ['loan-due-report', 'savings-report']]
            session.list_tools.return_value = SimpleNamespace(tools=finance + [tool], nextCursor=None)
            session.call_tool.return_value = CallToolResult(content=[], structuredContent={
                'operation': 'employee_total', 'ok': True,
                'data': {'result': {'truncated': False, 'rows': [{'TOTAL_EMPLOYEES': 7}]}}})
            question = 'How many employees across all statuses?'
            names = {TOOL, 'loan-due-report', 'savings-report'}
            self.tool.requires_approval = True
            self.tool.save()
            pending = run(config, self.user, question, names)
            self.assertTrue(pending['approval_required'])
            session.call_tool.assert_not_awaited()
            self.tool.requires_approval = False
            self.tool.save()
            total = run(config, self.user, question, names)
            self.assertEqual(total['raw']['structuredContent']['rows'], [{'Employees': 7}])
            session.call_tool.assert_awaited_once_with(TOOL, arguments={'operation': 'employee_total', 'params': {}})
            session.call_tool.reset_mock()
            session.call_tool.return_value = CallToolResult(content=[], structuredContent=self.response)
            output = run(config, self.user, 'top 1 gender by employee count', {TOOL})
            model.assert_not_awaited()
            self.assertEqual(output['plan']['selection_mode'], 'governed_hr')
            self.assertEqual(output['raw']['structuredContent']['rows'], [{'Gender': 'F', 'Employees': 5}])
            self.assertEqual(output['plan']['params']['semantic_plan'], self.plan)
            SemanticDataset.objects.update(active=False)
            self.assertEqual(run(config, self.user, 'top 1 gender by employee count', {TOOL})['status'], 'blocked')
            SemanticDataset.objects.update(active=True)
            self.user.groups.clear()
            self.assertEqual(run(config, self.user, 'top 1 gender by employee count', {TOOL})['status'], 'blocked')
            session.call_tool.assert_awaited_once_with(TOOL, arguments={
                'operation': 'employee_gender_summary', 'params': {}})

            self.user.groups.add(Group.objects.get(name='HR Analytics'))

            async def revoke(*args, **kwargs):
                from asgiref.sync import sync_to_async
                await sync_to_async(self.user.groups.clear)()
                return session.call_tool.return_value

            session.call_tool.side_effect = revoke
            with self.assertRaises(gateway.GatewayError) as caught:
                run(config, self.user, 'top 1 gender by employee count', {TOOL})
            self.assertEqual(caught.exception.code, 'permission_denied')
            self.assertEqual(session.call_tool.await_count, 2)
