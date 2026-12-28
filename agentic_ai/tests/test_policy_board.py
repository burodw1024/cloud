from unittest.mock import patch
from django.contrib.auth.models import User
from django.core import signing
from django.test import TestCase
from django.urls import reverse
from agentic_ai import policy_board as board
from agentic_ai.models import AgentTool, LoanBranch, LoanZone, LoanAccessEvent, UserToolAccess


class BoardTests(TestCase):
    def setUp(self):
        self.root = User.objects.create_superuser('root', password='sample')
        self.user = User.objects.create_user('reader')
        self.url = reverse('agentic_ai:policy_board')
        self.data = dict(reason='Approval 123', people='username,division,department,designation\nreader,D,Audit,Officer',
                         rules='username,division,department,designation,tools,branches\n,,Audit,,audit,001')
        AgentTool.objects.create(name='audit', loan_access_mode='UI')
        LoanBranch.objects.create(code='001', zone=LoanZone.objects.create(code='Z'))

    def test_board(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.client.force_login(self.root)
        self.assertContains(self.client.get(self.url), 'Access dashboard')

    def test_batch(self):
        rows, ticket = board.process(self.root, self.data)
        self.assertFalse(UserToolAccess.objects.exists())
        digest = signing.loads(ticket, salt=board.SALT)[2]
        board.process(self.root, self.data, digest)
        self.assertEqual(board._authorized_names(self.user), {'audit'})
        self.assertEqual(self.user.loan_access_policy.branches.get().code, '001')
        self.assertEqual(LoanAccessEvent.objects.count(), 1)
        with self.assertRaises(ValueError):
            board.process(self.root, self.data, digest)

    def test_rollback(self):
        digest = signing.loads(board.process(self.root, self.data)[1], salt=board.SALT)[2]
        with patch.object(board, 'record_event', side_effect=RuntimeError), self.assertRaises(RuntimeError):
            board.process(self.root, self.data, digest)
        self.assertFalse(UserToolAccess.objects.exists())

    def test_conflict(self):
        self.data['rules'] += '\nreader,,,,NONE,NONE'
        with self.assertRaises(ValueError):
            board.process(self.root, self.data)

    def test_upload_and_revoke(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        import re
        self.client.force_login(self.root)
        for tools in ('audit,001', 'NONE,NONE'):
            response = self.client.post(self.url, {
                'people': SimpleUploadedFile('people.csv', self.data['people'].encode()),
                'rules': SimpleUploadedFile('rules.csv', self.data['rules'].replace('audit,001', tools).encode()),
                'reason': self.data['reason']})
            ticket = re.search(r'name="ticket" value="([^"]+)"', response.content.decode())[1]
            self.assertEqual(self.client.post(self.url, {'ticket': ticket}).status_code, 302)
        self.assertEqual(board._authorized_names(self.user), set())
        self.assertEqual(self.user.loan_access_policy.mode, 'NONE')
        self.assertContains(self.client.get(self.url), 'Last import')

    def builder_preview(self, **fields):
        self.client.force_login(self.root)
        data = dict(target='user', user=self.user.pk, effect='allow', scope='branch',
                    geo_branch='001', tools='audit', reason='Approved by admin')
        response = self.client.post(self.url, dict(data, **fields))
        self.assertContains(response, 'Apply 1 replacements')
        return response.context['ticket']

    def test_group_membership_change(self):
        from django.contrib.auth.models import Group
        group = Group.objects.create(name='Audit')
        self.user.groups.add(group)
        token = self.builder_preview(target='group', group=group.pk)
        User.objects.create_user('second').groups.add(group)
        self.assertContains(self.client.post(self.url, {'ticket':token}), 'Access changed')
        self.assertFalse(UserToolAccess.objects.exists())

    def test_default_preserves_override_and_excludes_staff(self):
        other = User.objects.create_user('exception')
        UserToolAccess.objects.create(user=other)
        User.objects.create_user('staff', is_staff=True)
        token = self.builder_preview(target='default')
        self.assertEqual(self.client.post(self.url, {'ticket':token}).status_code, 302)
        self.assertEqual(board._authorized_names(self.user), {'audit'})
        self.assertEqual(board._authorized_names(other), set())
        self.assertEqual(UserToolAccess.objects.count(), 2)

    def test_division_expansion_and_deny(self):
        from agentic_ai.models import LoanDivision
        LoanDivision.objects.create(code='D1',name='Division')
        LoanZone.objects.update(division_code='D1')
        LoanBranch.objects.create(code='002',zone=LoanZone.objects.get())
        token = self.builder_preview(scope='division',geo_division='D1')
        self.client.post(self.url, {'ticket':token})
        self.assertEqual(self.user.loan_access_policy.branches.count(),2)
        token = self.builder_preview(scope='none',effect='deny',tools=[])
        self.client.post(self.url, {'ticket':token})
        self.assertEqual(board._authorized_names(self.user),set())
        self.assertEqual(LoanAccessEvent.objects.filter(action='board_policy').count(),2)

    def test_template_does_not_grant(self):
        self.client.force_login(self.root)
        response = self.client.post(self.url, dict(target='user',effect='allow',scope='branch',
            geo_branch='001',tools='audit',reason='Audit template',save='yes'))
        self.assertEqual(response.status_code,302)
        template = LoanAccessEvent.objects.get(action='board_template')
        self.assertContains(self.client.get(self.url, {'reuse':template.pk}), 'Audit template')
        self.assertFalse(UserToolAccess.objects.exists())

    def test_roster_selection_and_protected_override(self):
        digest = signing.loads(board.process(self.root,self.data)[1],salt=board.SALT)[2]
        board.process(self.root,self.data,digest)
        self.client.force_login(self.root)
        fields = dict(target='roster',department='Audit',effect='deny',scope='none',reason='Closed access')
        self.assertContains(self.client.post(self.url,fields),'eligible accounts')
        response = self.client.post(self.url,dict(fields,replace='yes'))
        self.assertContains(response,'Apply 1 replacements')
        self.client.post(self.url,{'ticket':response.context['ticket']})
        self.assertEqual(board._authorized_names(self.user),set())
