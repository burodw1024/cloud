from io import BytesIO
from unittest.mock import patch

import pymupdf
import requests
from django.contrib.auth.models import Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from docx import Document

from .models import Review, Vacancy
from .screen import screen


@patch.dict('os.environ', RECRUITMENT_OLLAMA_URL='')
class ScreeningTests(TestCase):
    root = '/agentic/recruitment/'

    def setUp(self):
        self.user = User.objects.create_user('hr')
        self.client.force_login(self.user)
        self.permission = Permission.objects.get(codename='screen_cv')
        self.user.user_permissions.add(self.permission)
        self.client.post(self.root, {'title': 'Engineer', 'criteria': 'Kafka\nPython'})
        self.job = Vacancy.objects.get()
        self.url = f'{self.root}{self.job.pk}/'

    def send(self, name, data):
        return self.client.post(self.url, {'action': 'upload', 'cv': SimpleUploadedFile(name, data)})

    def test_access(self):
        other = User.objects.create_user('other')
        self.client.force_login(other)
        self.assertEqual(self.client.get(self.root).status_code, 403)
        other.user_permissions.add(self.permission)
        self.assertNotContains(self.client.get(self.root), 'Engineer</')
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url, {'action': 'delete'}).status_code, 404)

    def test_docx_and_review(self):
        doc = Document()
        doc.add_table(rows=1, cols=1).cell(0, 0).text = 'Kafka <script>bad()</script>'
        out = BytesIO()
        doc.save(out)
        self.assertEqual(self.send('cv.docx', out.getvalue()).status_code, 200)
        self.assertIn('Duplicate', self.send('copy.docx', out.getvalue()).json()['message'])
        app = self.job.applications.get()
        self.assertFalse(app.reviews.exists())
        self.assertContains(self.client.get(self.url), 'Kafka &lt;script&gt;')
        data = {'action': 'review', 'application': app.pk, 'decision': 'Hold', 'note': 'Verify Kafka'}
        self.client.post(self.url, data)
        self.assertContains(self.client.get(self.url), 'Verify Kafka')
        self.client.post(self.url, {'action': 'delete'})
        self.assertFalse(Review.objects.exists())

    def test_pdf(self):
        with pymupdf.open() as doc:
            doc.new_page().insert_text((50, 50), 'Python development')
            self.assertEqual(self.send('text.pdf', doc.tobytes()).status_code, 200)
        self.assertContains(self.client.get(self.url), 'Page 1')
        self.assertEqual(self.send('bad.pdf', b'%PDFbroken').status_code, 400)
        self.assertEqual(self.send('bad.docx', b'invalid').status_code, 400)
        self.assertEqual(self.job.applications.count(), 1)

    @patch('recruitment.screen.requests.post')
    def test_vectors(self, post):
        with patch.dict('os.environ', RECRUITMENT_OLLAMA_URL='http://ollama:11434'):
            x, y = [1, 0]+[0]*1022, [0, 1]+[0]*1022
            post.return_value.json.return_value = {'embeddings': [x, y, x]}
            args = (['data'], [('first', 'other'), ('second', 'analytics')])
            self.assertEqual(screen(*args)[1][0]['passages'][0][0], 'second')
            post.side_effect = requests.Timeout
            self.assertIn('fallback', screen(*args)[0])

    def candidate(self, text, job=None):
        return (job or self.job).applications.create(
            filename=text + '.pdf', digest=text, method='Keyword search',
            evidence=[{'criterion': criterion, 'passages': [['Page 1', text]]}
                      for criterion in self.job.requirements])

    def test_search_followup_comparison_and_scope(self):
        a = self.candidate('Python Kafka')
        b = self.candidate('Python SQL')
        other = Vacancy.objects.create(owner=self.user, title='Other', requirements=['Kafka'])
        c = self.candidate('Secret Python', other)
        result = self.client.post(self.url, {'action': 'search', 'query': 'Find candidates with Python'})
        self.assertContains(result, b.filename)
        self.assertNotContains(result, c.filename)
        result = self.client.post(self.url, {'action': 'search', 'term': ['Python'],
                                            'query': 'Who also worked with Kafka?'})
        self.assertContains(result, a.filename)
        self.assertNotContains(result, b.filename)
        result = self.client.post(self.url, {'action': 'compare', 'selected': [a.pk, b.pk]})
        self.assertContains(result, 'Compare evidence')
        self.assertContains(result, '<td>', count=4)
        for data in [{'action': 'compare', 'selected': [a.pk, c.pk]},
                     {'action': 'analyze', 'application': c.pk}]:
            self.assertIn(self.client.post(self.url, data).status_code, [400, 404])

    def test_metrics_use_current_decision(self):
        a = self.candidate('Python')
        self.candidate('SQL')
        for state in ['Hold', 'Reopen', 'Shortlist']:
            a.reviews.create(reviewer=self.user, decision=state, note='test')
        for url in [self.root, self.url]:
            self.assertEqual(self.client.get(url).context['metrics'], {
                'Applications': 2, 'Shortlisted': 1, 'Pending': 1, 'On hold': 0, 'Declined': 0})

    @patch('recruitment.assistant.requests.post')
    def test_analysis_requires_verbatim_evidence(self, post):
        import json
        app = self.candidate('Python and SQL')
        post.return_value.json.return_value = {'message': {'content': json.dumps({
            'facts': [{'section': 'Skills', 'passage': 0, 'quote': v} for v in ['Python', 'Oracle']],
            'questions': [{'requirement': 1, 'text': 'How do you test Python pipelines?'}]})}}
        data = {'action': 'analyze', 'application': app.pk}
        with patch.dict('os.environ', RECRUITMENT_OLLAMA_URL='http://ollama:11434'):
            self.client.post(self.url, data)
        app.refresh_from_db()
        self.assertEqual([f['quote'] for f in app.analysis['facts']], ['Python'])
        self.assertContains(self.client.get(self.url), 'How do you test Python pipelines?')
        self.assertFalse(app.reviews.exists())
        self.client.post(self.url, data)
        self.assertContains(self.client.get(self.url), 'Previous analysis retained')
        self.assertContains(self.client.get(self.url), 'How do you test Python pipelines?')
        other = self.candidate('SQL')
        self.client.post(self.url, dict(data, application=other.pk))
        self.assertContains(self.client.get(self.url), 'Template questions')

    @patch('recruitment.screen.requests.post')
    def test_rerank_and_timeout(self, post):
        args = (['SQL'], [('one', 'SQL'), ('two', 'database')])
        with patch.dict('os.environ', RECRUITMENT_RERANK_URL='http://tei'):
            post.return_value.json.return_value = [{'index': 0, 'score': 0}, {'index': 1, 'score': 1}]
            self.assertEqual(screen(*args)[1][0]['passages'][0][0], 'two')
            post.side_effect = requests.Timeout
            row = screen(*args)[1][0]
            self.assertEqual(row['stage'], 'Reranker unavailable')
            self.assertEqual(len(row['passages']), 1)
