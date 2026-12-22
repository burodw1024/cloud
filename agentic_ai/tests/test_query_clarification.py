from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import path
from mcp.types import Tool, CallToolResult

from agentic_ai import api, mcp_gateway as gateway
from agentic_ai.models import AgentTool, BusinessModule, UserToolAccess
from agentic_ai.query_clarification import suggestions, offer, resolve

urlpatterns = [path('ask/', api.agentic_query_api)]


@override_settings(ROOT_URLCONF=__name__)
class ClarificationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('operator')
        self.client.force_login(self.user)
        self.module = BusinessModule.objects.create(slug='inventory', name='Inventory')
        self.tool = AgentTool.objects.create(name='stock', module=self.module, example_question='Warehouse stock')
        self.other = AgentTool.objects.create(name='other', example_question='Warehouse stocks')
        self.access = UserToolAccess.objects.create(user=self.user)
        self.access.tools.add(self.tool, self.other)

    def ask(self, message, token=''):
        return self.client.post('/ask/', {'module': 'inventory', 'message': message,
                               'clarification_id': token}, content_type='application/json').json()

    def test_conversation(self):
        @asynccontextmanager
        async def transport(*args, **kwargs):
            yield None, None, None

        session = AsyncMock()
        session.__aenter__.return_value = session
        tools = [Tool(name=n, inputSchema={'type': 'object', 'properties': {}}) for n in ('stock', 'other')]
        session.list_tools.return_value = SimpleNamespace(tools=tools, nextCursor=None)
        session.call_tool.return_value = CallToolResult(content=[], structuredContent={'stock': 18})
        config = dict(url='https://example.org/mcp', token='', timeout=5, request_timeout=10,
                      model='test', provider='ollama')
        with (patch.object(gateway, 'gateway_enabled', return_value=True),
              patch.object(gateway, 'load_config', side_effect=lambda: dict(config)),
              patch('mcp.client.streamable_http.streamablehttp_client', transport),
              patch('mcp.ClientSession', return_value=session),
              patch.object(gateway, '_model_response', side_effect=[
                  {'message': {'content': 'Please clarify'}},
                  {'message': {'tool_calls': [{'function': {'name': 'mcp_tool_0', 'arguments': {}}}]}},
                  {'message': {'content': 'Please clarify'}}]) as model):
            first = self.ask('warehuse stok')
            self.assertEqual(first.get('choices'), ['Warehouse stock'], first)
            session.call_tool.assert_not_awaited()
            token = first['clarification_id']
            answer = self.ask('yes', token)
            self.assertTrue(answer.get('tool_executed'), answer)
            self.assertEqual(model.await_args_list[1].args[1]['messages'][-1]['content'], 'Warehouse stock')
            self.ask('yes', token)
            another = self.ask('warehuse stok')
            self.access.tools.remove(self.tool)
            self.assertFalse(self.ask('১', another['clarification_id'])['ok'])
            session.call_tool.assert_awaited_once_with('stock', arguments={})

    def test_numbered_choice_does_not_reoffer_or_hide_errors(self):
        question = 'Count employees by department'
        for reply, name in [('1', 'stock'), ('১', '')]:
            initial = dict(ok=True, kind='clarification', _choices=[(question, name), ('Other', 'other')])
            failure = dict(ok=False, code='invalid_hr_plan', http_status=422, answer='Check report activation.')
            with patch.object(api, 'execute_query', side_effect=[initial, failure]) as run:
                prompt = self.ask('department totals')
                result = self.ask(reply, prompt['clarification_id'])
                self.assertEqual(run.call_count, 2)
                self.assertEqual(run.call_args.kwargs['query'], question)
                self.assertEqual(run.call_args.kwargs['confirmed_tool'], name)
                self.assertFalse(run.call_args.kwargs['clarify'])
                self.assertEqual(result['code'], 'invalid_hr_plan')
                self.assertNotIn('clarification_id', result)

    def test_confirmed_ambiguity_stops(self):
        def ambiguous(**kwargs):
            return dict(ok=True, kind='clarification', answer='Choose again',
                        tool_executed=False, _choices=[('Warehouse stock', 'stock')])
        with patch.object(api, 'execute_query', side_effect=ambiguous):
            prompt = self.ask('stock')
            result = self.ask('1', prompt['clarification_id'])
            self.assertEqual(result['code'], 'confirmed_query_unresolved')
            self.assertNotIn('choices', result)
            self.assertNotIn('context_id', result)

    def test_live_required_fields(self):
        for key in ('warehouse_code', 'report_date', 'region_id'):
            schema = dict(type='object', properties={key: {'type': 'string'}}, required=[key])
            message = {'tool_calls': [{'function': {'name': 'alias', 'arguments': {}}}]}
            with self.assertRaises(gateway.GatewayError) as error:
                gateway._validate_call(message, {'alias': 'stock'}, {'alias': schema})
            self.assertEqual(error.exception.missing_fields, (key,))

    async def test_detail_preview_retains_tool(self):
        from agentic_ai.query_clarification import interpret_reply
        with patch.object(gateway, '_model_response') as model:
            model.return_value = {'message': {'content': '{"action":"preview","question":"Stock at site 005"}'}}
            preview = await interpret_reply(dict(provider='ollama', model='test'), '005',
                                            dict(question='Stock', pinned_tool='private_tool'))
            self.assertEqual(preview['_choices'], [('Stock at site 005', 'private_tool')])
            self.assertNotIn('private_tool', str(model.await_args))

    def test_ambiguity_and_isolation(self):
        req = SimpleNamespace(user=self.user, session=self.client.session)
        options = [('First', 'stock'), ('Second', 'stock')]
        token = offer(req, 'inventory', 'stock', {'_choices': options})['clarification_id']
        self.assertTrue(resolve(req, 'other', '1', token)[2])
        self.assertTrue(resolve(req, 'inventory', 'yes', token)[2])
        self.assertEqual(resolve(req, 'inventory', '২', token), ('Second', 'stock', None))
        self.assertTrue(resolve(req, 'inventory', '2', token)[2])

    def test_preserve_numbers_and_constrain_model(self):
        def suggest(q):
            return suggestions(self.user, q, {'stock'}, {}, {}, 'inventory', {'provider':'ollama','model':'test'})
        with patch.object(gateway, '_model_response', return_value={'message': {'content': '1'}}) as model:
            self.assertFalse(suggest('Warehouse stock 0023'))
            model.assert_not_awaited()
            self.assertEqual(suggest('মজুত কত'), [('Warehouse stock', 'stock')])
            self.assertNotIn('tools', model.await_args.args[1])
            model.return_value = {'message': {'content': 'other tool'}}
            self.assertFalse(suggest('মজুত কত'))

    def test_dynamic_preview_without_examples(self):
        self.tool.example_question = ''
        self.tool.save()
        config = dict(provider='ollama', model='test', state={'_readonly': {'stock'}})
        def suggest():
            return suggestions(self.user, 'stock 005', {'stock'}, {}, {}, 'inventory', config)
        with patch.object(gateway, '_model_response') as model:
            model.return_value = {'message': {'content': '{"index":0,"question":"Show stock 005"}'}}
            self.assertEqual(suggest(), [('Show stock 005', 'stock')])
            self.assertNotIn('tools', model.await_args.args[1])
            model.return_value = {'message': {'content': '{"index":0,"question":"Show stock 5"}'}}
            self.assertEqual(suggest(), [])
            config['state']['_readonly'].clear()
            self.assertEqual(suggest(), [])
            self.assertEqual(model.await_count, 2)

    def test_cancel_and_expiry(self):
        req = SimpleNamespace(user=self.user, session=self.client.session)
        token = offer(req, 'inventory', 'stock', {'_choices': [('Stock', 'stock')]})['clarification_id']
        self.assertIn('Cancelled', resolve(req, 'inventory', 'না', token)[2])
        self.assertIn('expired', resolve(req, 'inventory', 'yes', token)[2])

    def test_context_preview_and_confirmation(self):
        from agentic_ai.query_clarification import remember, recall
        req = SimpleNamespace(user=self.user, session=self.client.session)
        last = dict(ok=True, tool_executed=True, answer='private rows')
        remember(req, 'inventory', 'Warehouse stock 005', last)
        token = last['context_id']
        self.assertIsNone(recall(req, 'other', token))
        self.assertIsNone(recall(SimpleNamespace(user=User(pk=999), session=req.session), 'inventory', token))
        self.assertIsNone(recall(SimpleNamespace(user=self.user, session=SimpleNamespace(session_key='x')),
                                 'inventory', token))
        config = dict(provider='ollama', model='test')
        with (patch.object(gateway, 'gateway_enabled', return_value=True),
              patch.object(gateway, 'load_config', return_value=config),
              patch.object(gateway, '_bounded_run') as run,
              patch.object(gateway, '_model_response', return_value={'message': {
                  'content': '{"action":"preview","question":"Warehouse stock 005 last month"}'}}) as model):
            preview = self.client.post('/ask/', dict(message='shudhu last month', module='inventory',
                                       context_id=token), content_type='application/json').json()
            self.assertEqual(preview.get('choices'), ['Warehouse stock 005 last month'], preview)
            self.assertNotIn('private rows', str(model.await_args))
            run.assert_not_called()
            self.assertEqual(recall(req, 'inventory', preview['context_id'])['question'], preview['choices'][0])
            run.return_value = dict(ok=True, answer='done', tool_executed=True)
            self.ask('yes', preview['clarification_id'])
            self.assertEqual(run.await_args.args[2], preview['choices'][0])

    async def test_untrusted_context_outputs(self):
        from agentic_ai.query_clarification import interpret_reply
        config = dict(provider='openai', model='test')
        with patch.object(gateway, '_model_response') as model:
            for output in ('bad', '{"action":"preview","question":"Stock 5"}',
                           '{"action":"new","tool":"other"}', '{"action":"ask","question":"Which date?"}',
                           '{"action":"new"}'):
                model.return_value = {'choices': [{'message': {'content': output}}]}
                result = await interpret_reply(config, 'Dhaka', {'question': 'stock 005'})
                if output == '{"action":"new"}':
                    self.assertIsNone(result)
                else:
                    self.assertFalse(result['tool_executed'])
                    self.assertNotIn('_choices', result)
            model.side_effect = TimeoutError
            self.assertFalse((await interpret_reply(config, 'Dhaka', {'question': 'stock'}))['tool_executed'])

    async def test_standalone_governed_count_does_not_require_memory_model(self):
        from agentic_ai.query_clarification import interpret_reply
        from agentic_ai.hr_intent import requested_plan
        config = dict(provider='ollama', model='test')
        with patch.object(gateway, '_model_response') as model:
            for query, category in (
                    ('give me female employee count', 'female'),
                    ('count male employees', 'male'),
                    ('how many women employees', 'female'),
                    ('মোট নারী কর্মী কতজন', 'female')):
                self.assertEqual(requested_plan(query),
                    dict(metric='employee_count', dimension='gender', category=category))
                self.assertIsNone(await interpret_reply(config, query,
                    {'question': 'total employees'}))
            model.assert_not_awaited()
        for query in ('female employee count in Dhaka', 'count male employees in 2025'):
            with self.assertRaises(ValueError):
                requested_plan(query)

    async def test_memory_failure_offers_exact_new_question_not_retyping(self):
        from agentic_ai.query_clarification import interpret_reply
        config = dict(provider='ollama', model='test')
        with patch.object(gateway, '_model_response', side_effect=TimeoutError):
            for query in ('female employee count', 'savings balance for branch 005',
                          'গত মাসের ঋণ আদায়'):
                result = await interpret_reply(config, query,
                    {'question': 'Warehouse stock 001', 'prompt': 'Which date?'})
                self.assertFalse(result['tool_executed'])
                self.assertTrue(result['_fresh_question'])
                self.assertEqual(result['_choices'], [(query, '')])
            result = await interpret_reply(config, '005',
                {'question': 'Warehouse stock'})
            self.assertNotIn('_choices', result)

    def test_catalog_assistance_for_natural_questions_and_unsupported_filters(self):
        from agentic_ai import query_clarification as clarification
        capabilities = [
            ('hr', 'employee_gender_summary', {'canonical_forms': ['Employee count by gender for <category>']}),
            ('savings', 'branch-summary', {'catalog': {'dataset': 'Savings'}}),
        ]
        config = dict(provider='ollama', model='test')
        with (patch.object(clarification, 'reporting_capabilities', return_value=capabilities),
              patch.object(clarification, 'propose_catalog_question') as propose,
              patch('agentic_ai.semantic_engine.compile_plan') as compile_plan):
            def ask(q, reply):
                propose.return_value = reply
                return clarification.catalog_assistance(self.user, q, {'hr', 'savings'},
                    {'hr': {}}, {'hr': {}}, config)
            result = ask('How many ladies are working here?', {
                'action': 'preview', 'index': 0, 'question': 'Employee count by gender for female'})
            self.assertEqual(result['_choices'], [('Employee count by gender for female', 'hr')])
            self.assertFalse(result['tool_executed'])
            compile_plan.assert_called_once()
            result = ask('Show savings branch 005', {
                'action': 'preview', 'index': 1, 'question': 'Savings report for branch 005'})
            self.assertEqual(result['_choices'], [('Savings report for branch 005', 'savings')])
            for reply in (
                {'action': 'preview', 'index': 1, 'question': 'Savings report for branch 5'},
                {'action': 'preview', 'index': 9, 'question': 'Savings report for branch 005'},
                {'action': 'unsupported'},
            ):
                result = ask('Show savings branch 005', reply)
                self.assertNotIn('_choices', result)
                self.assertFalse(result['tool_executed'])
            result = ask('Show female employees by department', {
                'action': 'preview', 'index': 0, 'question': 'female employee count by department'})
            self.assertNotIn('_choices', result)
            result = ask('Show savings report', {'action': 'ask', 'question': 'Which branch code?'})
            self.assertEqual(result['answer'], 'Which branch code?')

    def test_expired_context_can_confirm_exact_new_question(self):
        with patch.object(api, 'execute_query', return_value=dict(ok=True, answer='done', tool_executed=True)) as run:
            result = self.client.post('/ask/', dict(module='inventory', message='Warehouse stock 005',
                context_id='expired'), content_type='application/json').json()
            self.assertEqual(result['choices'], ['Warehouse stock 005'])
            run.assert_not_called()
            self.ask('yes', result['clarification_id'])
            self.assertEqual(run.call_args.kwargs['query'], 'Warehouse stock 005')

    def test_governed_group_ranking_is_compositional_and_preserves_constraints(self):
        from agentic_ai.hr_intent import requested_plan
        from agentic_ai.hr_reports import extended_result
        for question, operation in (
            ('top 3 departments by employee count', 'employee_department_summary'),
            ('top 3 branches by employee count', 'employee_branch_summary'),
            ('top 3 job titles by employee count', 'employee_designation_summary'),
        ):
            self.assertEqual(requested_plan(question),
                dict(report=operation, filters={}, order='desc', limit=3))
        self.assertEqual(requested_plan('total number of female staff'),
            dict(metric='employee_count', dimension='gender', category='female'))
        plan = requested_plan('which department has the most employees')
        raw = dict(ok=True, operation=plan['report'], data={'result': {'truncated': False}})
        _, results = extended_result(plan, raw, [
            {'DEPARTMENT': 'IT', 'TOTAL_EMPLOYEES': 10},
            {'DEPARTMENT': 'Operations', 'TOTAL_EMPLOYEES': 100},
            {'DEPARTMENT': 'Finance', 'TOTAL_EMPLOYEES': 20},
        ])
        self.assertEqual(results['rows'], [{'DEPARTMENT': 'Operations', 'TOTAL_EMPLOYEES': 100}])
        for question in ('top 3 departments by employee count in Dhaka',
                         'female employee count by department', 'top 3 branches by employee count last year'):
            with self.assertRaises(ValueError):
                requested_plan(question)


    def test_bangla_count_word_order_and_filter_safety(self):
        from agentic_ai.hr_intent import requested_plan
        for category, label in (('female', 'নারী'), ('female', 'মহিলা'), ('male', 'পুরুষ')):
            for noun in ('কর্মী', 'কর্মচারী', 'স্টাফ'):
                for question in (f'কত {label} {noun}র সংখ্যা?',
                                 f'কতজন {label} {noun} আছেন?',
                                 f'মোট {label} {noun}',
                                 f'{label} {noun}র সংখ্যা কত?'):
                    with self.subTest(question=question):
                        self.assertEqual(requested_plan(question),
                            dict(metric='employee_count', dimension='gender', category=category))
        for question in ('কত নারী কর্মচারীর সংখ্যা ঢাকায়?',
                         '২০২৫ সালে কত নারী কর্মচারীর সংখ্যা?',
                         'মোট সক্রিয় নারী কর্মী কতজন?',
                         'মোট নারী কর্মী বিভাগভিত্তিক কতজন?',
                         'না নারী কর্মচারীর সংখ্যা কত?'):
            with self.subTest(question=question), self.assertRaises(ValueError):
                requested_plan(question)

    async def test_equivalent_complete_question_skips_pending_clarification(self):
        from agentic_ai.query_clarification import interpret_reply
        config = dict(provider='ollama', model='test')
        with patch.object(gateway, '_model_response') as model:
            self.assertIsNone(await interpret_reply(config, 'কত নারী কর্মচারীর সংখ্যা?',
                {'question': 'মোট নারী কর্মী কতজন?', 'prompt': 'Which filter?'}))
            model.assert_not_awaited()

    def test_confirmed_freeform_filter_prompt_cannot_loop(self):
        initial = dict(ok=True, kind='clarification',
                       _choices=[('কত নারী কর্মচারীর সংখ্যা?', 'stock')])
        question = dict(ok=True, kind='clarification', tool_executed=False,
                        answer='কোন সিলেক্টর বা ফিল্টারে এই প্রশ্নটি প্রয়োগ করতে হবে?')
        with patch.object(api, 'execute_query', side_effect=[initial, question]) as run:
            first = self.ask('মোট নারী কর্মী কতজন?')
            result = self.ask('হ্যাঁ', first['clarification_id'])
            self.assertEqual(result['code'], 'confirmed_query_unresolved')
            self.assertNotIn('clarification_id', result)
            self.assertNotIn('context_id', result)
            self.assertEqual(run.call_count, 2)

    def test_confirmed_live_required_fields_are_preserved(self):
        initial = dict(ok=True, kind='clarification', _choices=[('Stock', 'stock')])
        missing = dict(ok=True, kind='clarification', tool_executed=False,
                       missing_fields=['warehouse_code'], answer='Which warehouse code?')
        with patch.object(api, 'execute_query', side_effect=[initial, missing]):
            first = self.ask('Stock report')
            result = self.ask('yes', first['clarification_id'])
            self.assertEqual(result['missing_fields'], ['warehouse_code'])
            self.assertEqual(result['kind'], 'clarification')


    def test_catalog_cannot_rewrite_complete_governed_filters(self):
        from agentic_ai import query_clarification as clarification
        capabilities = [
            ('hr', 'employee_gender_summary', {'canonical_forms': ['Employee count by gender for <category>']}),
            ('other', '', {'description': 'Other report'}),
        ]
        with (patch.object(clarification, 'reporting_capabilities', return_value=capabilities),
              patch.object(clarification, 'propose_catalog_question') as propose,
              patch('agentic_ai.semantic_engine.compile_plan') as compiler):
            for reply in (
                {'action': 'preview', 'index': 0, 'question': 'মোট পুরুষ কর্মী কতজন?'},
                {'action': 'preview', 'index': 1, 'question': 'Employee count'},
            ):
                propose.return_value = reply
                answer = clarification.catalog_assistance(self.user, 'কত নারী কর্মচারীর সংখ্যা?',
                    {'hr', 'other'}, {'hr': {}}, {'hr': {}}, dict(provider='ollama', model='test'))
                self.assertNotIn('_choices', answer)
                self.assertFalse(answer['tool_executed'])
            compiler.assert_not_called()
