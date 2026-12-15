import json

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from agentic_ai.models import AgentTool, SemanticDataset
from agentic_ai.semantic import catalog, resolve, present, describe
from agentic_ai.semantic_io import process, export_one


class DatasetImportTests(TestCase):
    def setUp(self):
        self.tool = AgentTool.objects.create(name='report')
        self.doc = dict(domain='HR', title='Employees', tool='report', grain='Overall',
                        operation='total', response_path='data.result.rows',
                        columns=[dict(key='N', label='Count', label_bn='জনবল', kind='count')],
                        examples=['How many?'], synonyms=[dict(term='staff', target='N')])
        self.raw = json.dumps([self.doc, dict(self.doc, operation='other')])

    def test_preview_and_dispatch(self):
        changes, token = process(self.raw, 1)
        self.assertFalse(SemanticDataset.objects.exists())
        process(self.raw, 1, token)
        self.assertFalse(catalog(['report']))
        SemanticDataset.objects.update(active=True)
        grouped = catalog(['report'])['report']
        self.assertIn('other', describe(grouped))
        self.assertFalse(catalog(['unrelated']))
        for args in [dict(operation='unknown', params={}), dict(operation='total', params={'x': 2})]:
            with self.assertRaises(ValueError):
                resolve(grouped, args)
        d = resolve(grouped, dict(operation='total', params={}))
        result = {'rows': [{'N': 7, 'private': 8}], 'truncated': False}
        response = {'ok': True, 'operation': 'total', 'data': {'result': result}}
        _, table = present(d, 'জনবল', {}, [json.dumps(response)])
        self.assertEqual(table['rows'], [{'জনবল': 7}])
        result['truncated'] = True
        with self.assertRaises(ValueError):
            present(d, '', {'structuredContent': response}, [])
        with self.assertRaises(ValueError):
            process(self.raw, 1)

    def test_rollback_and_stale(self):
        for bad in [self.doc, dict(self.doc, operation='other', tool='unknown'),
                    dict(self.doc, operation='other', synonyms=[dict(term='wrong', target='X')])]:
            with self.assertRaises(ValueError):
                process(json.dumps([self.doc, bad]), 1)
            self.assertFalse(SemanticDataset.objects.exists())
        _, token = process(self.raw, 1)
        process(self.raw, 1, token)
        d = SemanticDataset.objects.get(operation='total')
        self.assertEqual(export_one(d)['examples'], self.doc['examples'])
        _, token = process(self.raw, 1)
        SemanticDataset.objects.filter(pk=d.pk).update(title='Edited')
        with self.assertRaises(ValueError):
            process(self.raw, 1, token)
        d.refresh_from_db()
        self.assertEqual(d.title, 'Edited')
        _, token = process(self.raw, 1)
        process(self.raw, 1, token)
        self.assertEqual(SemanticDataset.objects.count(), 2)
        self.assertEqual(d.semanticexample_set.count(), 1)

    def test_admin(self):
        url = reverse('admin:agentic_ai_semanticdataset_import')
        self.client.force_login(User.objects.create_user('staff-import', is_staff=True))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(User.objects.create_superuser('owner-import', password=None))
        self.assertContains(self.client.get(reverse('admin:agentic_ai_semanticdataset_changelist')), 'Import JSON')
        response = self.client.post(url, {'file': SimpleUploadedFile('hr.json', self.raw.encode())})
        self.assertContains(response, 'Apply inactive drafts')
        self.assertFalse(SemanticDataset.objects.exists())
        self.assertEqual(self.client.post(url, {'payload': self.raw,
                         'confirmation': response.context['confirmation']}).status_code, 302)
        self.assertEqual(SemanticDataset.objects.count(), 2)

    def test_mcp_dispatch(self):
        from contextlib import asynccontextmanager
        from types import SimpleNamespace
        from unittest.mock import patch, AsyncMock
        from asgiref.sync import async_to_sync
        from mcp.types import Tool, CallToolResult
        from agentic_ai import mcp_gateway
        from agentic_ai.models import UserToolAccess

        @asynccontextmanager
        async def transport(*args, **kwargs):
            yield None, None, None

        _, token = process(self.raw, 1)
        process(self.raw, 1, token)
        SemanticDataset.objects.filter(operation='total').update(active=True)
        user = User.objects.create_user('hr-analyst')
        UserToolAccess.objects.create(user=user).tools.add(self.tool)
        schema = dict(type='object', properties={'operation': {'type': 'string'}, 'params': {'type': 'object'}})
        tool = Tool(name='report', inputSchema=schema)
        session = AsyncMock()
        session.__aenter__.return_value = session
        session.list_tools.return_value = SimpleNamespace(tools=[tool], nextCursor=None)
        session.call_tool.return_value = CallToolResult(content=[], structuredContent={
            'operation': 'total', 'ok': True, 'data': {'result': {'rows': [{'N': 5, 'hidden': 'secret'}]}}})
        config = dict(url='https://example.org/mcp', token='', timeout=5, _datasets=catalog(['report']))
        args = {'operation': 'total', 'params': {}}
        with (patch('mcp.client.streamable_http.streamablehttp_client', transport),
              patch('mcp.ClientSession', return_value=session),
              patch.object(mcp_gateway, '_select_tool', new=AsyncMock()) as select):
            select.return_value = ({}, ('report', args))
            output = async_to_sync(mcp_gateway._run)(config, user, 'staff', {'report'})
            self.assertEqual(output['raw']['structuredContent']['rows'], [{'Count': 5}])
            select.return_value = ({}, ('report', dict(operation='other', params={})))
            with self.assertRaises(mcp_gateway.GatewayError):
                async_to_sync(mcp_gateway._run)(config, user, 'other', {'report'})
            session.call_tool.assert_awaited_once_with('report', arguments=args)
