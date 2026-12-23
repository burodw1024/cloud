import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from agentic_ai.capability_guide import guide


class GuideTest(unittest.TestCase):
    def setUp(self):
        self.tools = [dict(name='hr', title='Oracle Hr Analytics', description='Staff reports', example='Count staff?'),
                      dict(name='pay', title='Payroll', description='', example='')]
        self.gateway = SimpleNamespace(gateway_enabled=lambda: True, _authorized_names=lambda u: {'hr', 'pay'})
        self.rows = [('hr', 'count', 'Count staff?'), ('hr', 'count', ' count STAFF? '),
                     ('hr', 'count', 'মোট নারী কর্মী কতজন?'), ('pay', '', 'Payroll total?'),
                     ('', 'people', 'Show overview'), ('', 'other', 'Wrong section')]
        modules = {
            'workspace': SimpleNamespace(workspace_context=lambda u, m: dict(
                capabilities=self.tools, selected_module={'name': 'People'} if m == 'people' else None)),
            'mcp_gateway': self.gateway,
            'semantic': SimpleNamespace(catalog=lambda names: {}),
            'semantic_engine': SimpleNamespace(allowed_policies=lambda *args: {}),
            'query_clarification': SimpleNamespace(examples=lambda *args: self.rows),
        }
        mock = patch.dict(sys.modules, {'agentic_ai.' + key: value for key, value in modules.items()})
        mock.start()
        self.addCleanup(mock.stop)
        live = patch("agentic_ai.capability_guide.live_questions", return_value=[])
        self.live_patch = live
        live.start()
        self.addCleanup(live.stop)

    def test_exact_title_and_click(self):
        for target in (None, 'hr'):
            result = guide(1, '', 'Help me with Oracle Hr Analytics.', target)
            self.assertEqual(result['questions'], ['Count staff?', 'মোট নারী কর্মী কতজন?'])
            self.assertFalse(result['tool_executed'])

    def test_module(self):
        result = guide(1, 'people', 'Help me with People.', '@module')
        self.assertEqual(result['questions'][-2:], ['Payroll total?', 'Show overview'])

    def test_access_and_empty(self):
        self.gateway._authorized_names = lambda u: set()
        self.assertEqual(guide(1, '', 'Help', 'hr')['questions'], [])
        self.assertFalse(guide(1, '', 'Help', 'hidden')['ok'])
        self.assertFalse(guide(1, '', 'Help', '@module')['ok'])

    def test_ordinary_query(self):
        self.assertIsNone(guide(1, '', 'Help me with last month’s total.'))
        self.assertIsNone(guide(1, '', 'Count staff?'))

    def test_local_registry(self):
        self.gateway.gateway_enabled = lambda: False
        self.assertEqual(guide(1, '', 'Help', 'hr')['questions'], ['Count staff?'])

    def test_outage(self):
        with patch('agentic_ai.capability_guide.live_questions', side_effect=TimeoutError):
            result = guide(1, '', 'Help', 'hr')
        self.assertIn('Count staff?', result['questions'])
        self.assertIn('unavailable', result['answer'])

    def test_governed_excluded_from_live(self):
        with patch('agentic_ai.semantic_engine.allowed_policies', return_value={'hr': {'reports': {}}}), \
                patch('agentic_ai.capability_guide.live_questions') as live:
            guide(1, '', 'Help', 'hr')
            live.assert_not_called()

    def test_future_inventory(self):
        from agentic_ai.capability_guide import schema_questions
        tool = SimpleNamespace(annotations=SimpleNamespace(readOnlyHint=True, destructiveHint=False),
                               inputSchema=dict(type='object', required=['operation', 'warehouse'],
                                                properties=dict(operation=dict(enum=['stock_level']), warehouse={})))
        self.assertEqual(list(schema_questions(tool, 'Inventory')),
                         ['Show Inventory — stock level with warehouse=[warehouse].'])
        tool.annotations.destructiveHint = True
        self.assertFalse(list(schema_questions(tool, 'Inventory')))
        tool.annotations.destructiveHint = False
        tool.inputSchema['required'] = ['token']
        tool.inputSchema['properties']['token'] = {}
        self.assertFalse(list(schema_questions(tool, 'Inventory')))

    def test_live_sources(self):
        self.live_patch.stop()
        from agentic_ai.capability_guide import live_questions
        tools = [SimpleNamespace(name=n, annotations=None) for n in ('loan', 'saving', 'hidden')]
        self.gateway._authorized_names = lambda user: {'loan', 'saving'}
        self.gateway.load_config = lambda: {'request_timeout': 30}
        self.gateway.discover_gateway = lambda config: tools
        self.gateway.get_setting = lambda *args: 'loan'
        records = SimpleNamespace(filter=lambda **kw: SimpleNamespace(values_list=lambda *a, **k: kw['name__in']))
        def savings(visible):
            self.assertEqual([t.name for t in visible], ['loan', 'saving'])
            return [{'questions': ['Savings total?']}], ['saving']
        deps = {
            'asgiref.sync': SimpleNamespace(async_to_sync=lambda fn: fn),
            'agentic_ai.models': SimpleNamespace(AgentTool=SimpleNamespace(objects=records)),
            'agentic_ai.loan_access': SimpleNamespace(strip_server_authorization=lambda t: t,
                                                     own_access_summary=lambda user: {}),
            'agentic_ai.business_question_help': SimpleNamespace(savings_question_help=savings),
            'agentic_ai.loan_question_help': SimpleNamespace(loan_question_help=lambda *args: dict(
                help_tools=['loan'], question_groups=[{'questions': ['Loans due?']}])),
        }
        with patch.dict(sys.modules, deps):
            self.assertEqual(list(live_questions(1, {t.name:t.name for t in tools})),
                             ['Savings total?', 'Loans due?'])
