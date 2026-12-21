import json
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User, Group
from django.test import TestCase
from mcp.types import Tool, CallToolResult

from agentic_ai import mcp_gateway as gateway
from agentic_ai.hr_intent import requested_plan
from agentic_ai.hr_oracle_adapter import BASE_OPERATIONS, dispatch, input_schema, run_report
from agentic_ai.hr_reports import REPORTS, RANGE, SALARY, validate_params
from agentic_ai.models import AgentTool, SemanticDataset, UserToolAccess
from agentic_ai.semantic import catalog
from agentic_ai.semantic_engine import TOOL, allowed_policies, compile_plan, render, validate_policy
from agentic_ai.semantic_io import process

EXAMPLES = Path(__file__).resolve().parents[2] / 'examples' / 'semantics'


class ExtendedHRTests(TestCase):
    def setUp(self):
        self.policy = json.loads((EXAMPLES / 'hr-policy-extended.json').read_text())
        validate_policy(TOOL, self.policy)
        self.tool = AgentTool.objects.create(name=TOOL, semantic_policy=self.policy)
        self.user = User.objects.create_user('reporter')
        for name in ('HR Analytics', 'HR Reporting'):
            self.user.groups.add(Group.objects.create(name=name))
        UserToolAccess.objects.create(user=self.user).tools.add(self.tool)
        raw = (EXAMPLES / 'hr-extended.json').read_text()
        _, token = process(raw, self.user.pk)
        process(raw, self.user.pk, token)
        self.assertFalse(SemanticDataset.objects.filter(active=True).exists())
        SemanticDataset.objects.update(active=True)
        self.datasets = catalog([TOOL])
        self.config = dict(url='https://example.org/mcp', token='', timeout=5, _datasets=self.datasets,
                           _policies=allowed_policies(self.user, {TOOL}, self.datasets))
        self.conn = MagicMock()
        self.cursor = self.conn.cursor.return_value.__enter__.return_value

    def test_salary_clarification_respects_compensation_access(self):
        from agentic_ai.query_clarification import suggestions
        def choices(question):
            return suggestions(self.user, question, {TOOL}, self.config['_policies'], self.datasets, '')
        self.assertFalse(any('salary' in q.lower() for q, _ in choices('avg salry')))
        self.user.groups.add(Group.objects.create(name='HR Compensation'))
        self.assertEqual(choices('avg salry')[0], ('Average salary', TOOL))
        self.assertEqual(choices('গর বেতন কত?')[0], ('গড় বেতন কত', TOOL))

    def test_all_contracts(self):
        for op, spec in REPORTS.items():
            for q in spec.questions:
                with self.subTest(op=op, question=q):
                    plan = requested_plan(q)
                    args = compile_plan(self.policy, self.datasets[TOOL], plan, q)
                    self.assertEqual(args['operation'], op)
                    self.cursor.fetchmany.return_value = [tuple('2025-01' if k == 'MONTH' else 'Group'
                                                                for k in spec.labels) + (7,)]
                    data = run_report(self.conn, op, args['params'], allowed_operations={op})
                    _, table = render(plan, {'structuredContent': data}, [], self.policy, q)
                    self.assertEqual(table['columns'], list(spec.columns))
                    data['data']['result']['rows'][0]['EMPLOYEE_ID'] = 1
                    with self.assertRaises(ValueError):
                        render(plan, {'structuredContent': data}, [], self.policy, q)

    def test_range_and_denial(self):
        for start, end in [('2025-02-29', '2025-03-01'), ('2025-02-01', '2025-01-01'),
                           ('2024-01-01', '2025-01-01')]:
            with self.assertRaises(ValueError):
                validate_params(RANGE, dict(from_date=start, to_date=end))
        with self.assertRaises(PermissionError):
            run_report(self.conn, SALARY, {}, allowed_operations=set())
        self.cursor.execute.assert_not_called()
        self.cursor.fetchmany.return_value = [(0,)]
        run_report(self.conn, RANGE, dict(from_date='2024-02-29', to_date='2024-02-29'), allowed_operations={RANGE})
        self.assertEqual(self.cursor.execute.call_args.args[1],
                         dict(first_day=date(2024, 2, 29), after_last=date(2024, 3, 1)))
        with self.assertRaises(ValueError):
            compile_plan(dict(self.policy, reports={}), self.datasets[TOOL],
                         requested_plan('Average salary'), 'Average salary')

    def test_schema_and_legacy_dispatch(self):
        from jsonschema import validate, ValidationError
        allowed = BASE_OPERATIONS | set(REPORTS)
        original = MagicMock(return_value='existing response')
        for op in BASE_OPERATIONS:
            self.assertEqual(dispatch(self.conn, op, {}, allowed_operations=allowed,
                                      original_handler=original), 'existing response')
        for op, params in [(RANGE, {}), (SALARY, {'from_date': '2025-01-01'}),
                           ('employee_total', {'sql': 'unexpected'})]:
            with self.assertRaises(ValidationError):
                validate({'operation': op, 'params': params}, input_schema(allowed))
        with self.assertRaises(PermissionError):
            dispatch(self.conn, SALARY, {}, allowed_operations=BASE_OPERATIONS, original_handler=original)
        self.cursor.execute.assert_not_called()

    def test_gateway(self):
        @asynccontextmanager
        async def transport(*args, **kwargs):
            yield None, None, None

        session = AsyncMock()
        session.__aenter__.return_value = session
        schema = {'type': 'object', 'properties': {'operation': {'type': 'string', 'enum': ['employee_total']},
                                                    'params': {'type': 'object'}}, 'required': ['operation', 'params']}
        tool = Tool(name=TOOL, inputSchema=schema)
        session.list_tools.return_value = SimpleNamespace(tools=[tool], nextCursor=None)
        run = async_to_sync(gateway._run)
        with (patch('mcp.client.streamable_http.streamablehttp_client', transport),
              patch('mcp.ClientSession', return_value=session), patch.object(gateway, '_model_response') as model):
            with self.assertRaises(gateway.GatewayError) as caught:
                run(self.config, self.user, 'Average salary', {TOOL})
            self.assertEqual(caught.exception.code, 'hr_operation_unavailable')
            tool.inputSchema = input_schema(BASE_OPERATIONS | set(REPORTS))
            self.assertEqual(run(self.config, self.user, 'Average salary', {TOOL})['status'], 'blocked')
            scheduled = dict(self.config, scheduled=True)
            self.assertEqual(run(scheduled, self.user, 'গড় বেতন কত?', {TOOL})['status'], 'blocked')
            session.call_tool.assert_not_awaited()
            self.user.groups.add(Group.objects.create(name='HR Compensation'))
            for op, spec in REPORTS.items():
                self.cursor.fetchmany.return_value = [tuple('2025-01' if k == 'MONTH' else 'Group'
                                                            for k in spec.labels) + (7,)]
                params = requested_plan(spec.questions[0])['filters']
                response = run_report(self.conn, op, params, allowed_operations={op})
                session.call_tool.return_value = CallToolResult(content=[], structuredContent=response)
                result = run(self.config, self.user, spec.questions[0], {TOOL})
                for question in (*spec.questions, *(['গড় বেতন কত?'] if op == SALARY else [])):
                    with self.subTest(scheduled_question=question):
                        interactive = run(self.config, self.user, question, {TOOL})
                        scheduled_result = run(scheduled, self.user, question, {TOOL})
                        self.assertEqual(scheduled_result.pop('scheduled_dataset'), self.datasets[TOOL][op].pk)
                        self.assertEqual(scheduled_result, interactive)
                        self.assertEqual(scheduled_result['tool'], TOOL)
                        session.call_tool.assert_awaited_with(TOOL, arguments=dict(operation=op, params=params))
                self.assertTrue(result['ok'])
                session.call_tool.assert_awaited_with(TOOL, arguments=dict(operation=op, params=params))
            model.assert_not_called()
            # An unrelated tool stays visible to the common selector, but
            # selecting it must never dispatch it from a background job.
            other = Tool(name='unrelated', inputSchema={'type': 'object', 'properties': {}})
            session.list_tools.return_value = SimpleNamespace(tools=[tool, other], nextCursor=None)
            session.call_tool.reset_mock()
            with patch.object(gateway, '_select_tool', return_value=({}, (other.name, {}))) as select:
                blocked = run(scheduled, self.user, 'other request', {TOOL, other.name})
                self.assertEqual(blocked['status'], 'blocked')
                self.assertEqual({t.name for t in select.call_args.args[2]}, {TOOL, other.name})
            session.call_tool.assert_not_awaited()

    def test_new_module_uses_same_model_selection_and_live_permissions(self):
        from agentic_ai.models import BusinessModule
        module = BusinessModule.objects.create(name='Inventory', slug='inventory')
        record = AgentTool.objects.create(name='warehouse-stock', module=module)
        self.user.tool_access_policy.tools.add(record)
        tool = Tool(name=record.name, inputSchema={'type': 'object', 'properties': {}})
        session = AsyncMock()
        session.__aenter__.return_value = session
        session.list_tools.return_value = SimpleNamespace(tools=[tool], nextCursor=None)
        session.call_tool.return_value = CallToolResult(content=[], structuredContent={'stock': 8})

        @asynccontextmanager
        async def transport(*args, **kwargs):
            yield None, None, None

        def run(scheduled):
            config = dict(self.config, scheduled=scheduled, provider='ollama', model='test')
            return async_to_sync(gateway._run)(config, self.user, 'How much stock?', {record.name})

        selection = {'message': {'tool_calls': [{'function': {'name': 'mcp_tool_0', 'arguments': {}}}]}}
        with (patch('mcp.client.streamable_http.streamablehttp_client', transport),
              patch('mcp.ClientSession', return_value=session),
              patch.object(gateway, '_model_response', return_value=selection) as model):
            self.assertIn(record.name, gateway._authorized_names(self.user))
            self.assertEqual(run(False), run(True))
            self.assertEqual(model.await_args_list[0].args[1]['tools'], model.await_args_list[1].args[1]['tools'])
            self.assertEqual(session.call_tool.await_count, 2)
            module.is_active = False
            module.save()
            self.assertNotIn(record.name, gateway._authorized_names(self.user))
            self.assertEqual(run(True)['status'], 'blocked')
            self.assertEqual(session.call_tool.await_count, 2)

    def test_active_and_bangla_range(self):
        for question in ('How many active employees?', 'মোট সক্রিয় কর্মী কতজন?'):
            self.assertEqual(requested_plan(question),
                             dict(metric='employee_count', dimension='employment_status', category='regular'))
        self.assertEqual(requested_plan('২০২৫-০১-০১ থেকে ২০২৫-১২-৩১ পর্যন্ত কতজন কর্মী যোগদান করেছেন?'),
                         requested_plan('Employees joining between 2025-01-01 and 2025-12-31'))

    def test_nifi_dispatch(self):
        from agentic_ai.hr_nifi import dispatch_nifi
        invoke = MagicMock()
        for op in BASE_OPERATIONS | set(REPORTS):
            params = {'from_date': '2025-01-01', 'to_date': '2025-12-31'} if op == RANGE else {}
            labels = REPORTS[op].labels if op in REPORTS else {
                'employee_total': (), 'employee_gender_summary': ('GENDER',),
                'employee_status_summary': ('EMPSTATUS',)}[op]
            row = {key: '2025-01' if key == 'MONTH' else 'Group' for key in labels}
            row[REPORTS[op].measure if op in REPORTS else 'TOTAL_EMPLOYEES'] = 12
            payload = dict(operation=op, ok=True, data={'result': {'truncated': False, 'rows': [row]}})
            invoke.return_value = payload
            with self.subTest(op=op):
                result = dispatch_nifi(op, params, allowed_operations={op}, invoke=invoke)
                invoke.assert_called_with(op, params)
                self.assertEqual(result['operation'], op)
                payload['data']['result']['truncated'] = True
                with self.assertRaises(ValueError):
                    dispatch_nifi(op, params, allowed_operations={op}, invoke=invoke)
        invoke.reset_mock()
        with self.assertRaises(PermissionError):
            dispatch_nifi(SALARY, {}, allowed_operations=BASE_OPERATIONS, invoke=invoke)
        with self.assertRaises(ValueError):
            dispatch_nifi(RANGE, {'sql': 'unknown'}, allowed_operations={RANGE}, invoke=invoke)
        invoke.assert_not_called()

    def test_private_salary_schedule(self):
        from agentic_ai import scheduled_reports as schedules, dashboard_studio as studio
        from agentic_ai.models import DashboardExport
        self.user.is_staff = self.user.is_superuser = True
        self.user.save()
        job = SimpleNamespace(user_id=self.user.pk, question='গড় বেতন কত?', destination='superset', recipient='')
        result = dict(ok=True, tool_executed=True, tool=TOOL, scheduled_dataset=self.datasets[TOOL][SALARY].pk, answer="Average salary",
                      plan={'params': dict(version=2, operation=SALARY, params={})},
                      raw={'structuredContent': {'columns': list(REPORTS[SALARY].columns),
                           'rows': [dict(PERIOD='2026-11', CURRENCY='BDT', BASIS='Gross', AVERAGE_SALARY='123.45')]}})
        with (patch.object(schedules, 'available_destinations', return_value=[('superset', ''), ('gmail', '')]),
              patch.object(schedules, 'gateway_enabled', return_value=True),
              patch.object(schedules, 'run_mcp_query', return_value=result) as query,
              patch.object(schedules, 'record_report_result') as cache_report,
              patch.object(schedules, 'begin_delivery', return_value=True),
              patch.object(studio, 'configuration', return_value={}),
              patch.object(studio, 'publish_export', return_value=SimpleNamespace(status_code=200)) as publish):
            self.assertEqual(schedules.execute(job, lambda: False)[0], 'failed')
            group = Group.objects.create(name='HR Compensation')
            self.user.groups.add(group)
            job.destination = 'gmail'
            self.assertEqual(schedules.execute(job, lambda: False)[0], 'failed')
            publish.assert_not_called()
            self.assertTrue(query.call_args.kwargs['scheduled'])
            job.destination = 'superset'
            self.assertEqual(schedules.execute(job, lambda: False)[0], 'ready')
            publish.assert_called_once()
            cache_report.assert_not_called()
            export = DashboardExport.objects.get()
            self.assertEqual(export.source['operation'], SALARY)
            self.assertNotIn('rows', export.source)
            self.assertTrue(studio.current_authorization(self.user.pk, export.source))
            self.user.groups.remove(group)
            self.assertFalse(studio.current_authorization(self.user.pk, export.source))
