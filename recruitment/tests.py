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
