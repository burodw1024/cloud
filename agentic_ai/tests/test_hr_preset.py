from django.core.management import call_command
from django.test import TestCase
from agentic_ai.hr_preset import AgentTool, SemanticDataset, load_hr, OPERATIONS
from agentic_ai.semantic import present


class HRPresetTests(TestCase):
    def test_import(self):
        tool = AgentTool.objects.create(name='oracle-hr-analytics')
        call_command('import_hr_semantics', '--dry-run')
        self.assertFalse(SemanticDataset.objects.filter(tool=tool).exists())
        call_command('import_hr_semantics', '--apply')
        draft = load_hr(tool.pk)
        self.assertFalse(draft.active)
        self.assertEqual(draft.semanticexample_set.count(), 6)
        self.assertEqual(draft.semanticcolumn_set.count(), 3)
        for op, key in OPERATIONS.items():
            row = {'TOTAL_EMPLOYEES': 17}
            if key:
                row[key] = 'Example'
            result = {'truncated': False, 'rows': [row]}
            raw = {'structuredContent': {'ok': True, 'operation': op, 'data': {'result': result}}}
            _, table = present(draft, 'count', raw, [], hr_operation=op)
            self.assertEqual(table['rows'][0]['Employees'], 17)
            result['truncated'] = True
            with self.assertRaises(ValueError):
                present(draft, 'count', raw, [], hr_operation=op)
        draft.active = True
        draft.save()
        with self.assertRaises(ValueError):
            load_hr(tool.pk)
