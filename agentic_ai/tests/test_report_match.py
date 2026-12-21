from types import SimpleNamespace as NS
from unittest import TestCase
from jsonschema import Draft202012Validator

from agentic_ai.hr_intent import requested_plan
from agentic_ai.hr_reports import REPORTS
from agentic_ai.report_match import catalog_selection


class ReportMatchTests(TestCase):
    def test_catalog_wording(self):
        for op, report in REPORTS.items():
            for question in report.questions:
                with self.subTest(question=question):
                    self.assertEqual(requested_plan(question)['report'], op)
        for question in ('বিভাগভিত্তিক কর্মী সংখ্যা দেখাও।', 'শাখাভিত্তিক কর্মী সংখ্যা দেখান',
                         'পদবিভিত্তিক কর্মী সংখ্যা বলুন'):
            self.assertEqual(requested_plan(question), requested_plan(question.rsplit(' ', 1)[0] + ' কত'))

    def test_keep_constraints(self):
        for extra in ('0253', 'গত মাসে', 'শীর্ষ ১০', 'শুধু নারী'):
            with self.assertRaises(ValueError):
                requested_plan(extra + ' বিভাগভিত্তিক কর্মী সংখ্যা দেখাও')
        with self.assertRaises(ValueError):
            requested_plan('Employee count by department for yesterday')

    def setUp(self):
        self.data = NS(title='Warehouse balances',
                       semanticparameter_set=NS(all=lambda: []),
                       semanticexample_set=NS(all=lambda: [NS(question='গুদামের মজুত কত')]))
        self.config = {'_datasets': {'inventory': {'live_operation': self.data}}}
        self.tool = NS(name='inventory', annotations=NS(readOnlyHint=True, destructiveHint=False),
                       inputSchema={'type': 'object', 'required': ['operation', 'params'],
                                    'properties': {'operation': {'enum': ['live_operation']},
                                                   'params': {'type': 'object'}}})

    def match(self, q='গুদামের মজুত দেখাও'):
        return catalog_selection(self.config, q, [self.tool], Draft202012Validator)

    def test_dynamic_operation(self):
        expected = ('inventory', {'operation': 'live_operation', 'params': {}})
        self.assertEqual(self.match(), expected)
        self.assertEqual(self.match('Show me the warehouse balances'), expected)
        self.assertIsNone(self.match('Warehouse balances for 0253'))
        self.config['_datasets']['inventory']['other'] = self.data
        self.assertIsNone(self.match())

    def test_live_required_input(self):
        self.tool.inputSchema['properties']['params']['required'] = ['location']
        self.assertIsNone(self.match())
        del self.tool.inputSchema['properties']['params']['required']
        self.data.semanticparameter_set.all = lambda: [NS(key='region')]
        self.assertIsNone(self.match())

    def test_no_policy_or_write_bypass(self):
        self.tool.annotations.readOnlyHint = False
        self.assertIsNone(self.match())
        self.tool.annotations.readOnlyHint = True
        self.config['_policies'] = {'inventory': {}}
        self.assertIsNone(self.match())
